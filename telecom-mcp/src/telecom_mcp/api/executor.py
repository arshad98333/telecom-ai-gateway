"""The one path a tool call takes. Nothing executes any other way.

Order matters and is fixed: authorize, then deduplicate, then admit, then execute with
a time budget, then record. Every branch out of this function writes exactly one audit
record, so "we have no record of that call" is not a reachable state.

The executor returns either a validated tool output or an error envelope. It never
raises at its boundary, because the transport above it must always be able to answer
the agent with something safe to say to a customer.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from telecom_mcp.adapters.backend import TelecomBackend
from telecom_mcp.adapters.call_context import CallContext, reset_call, set_call
from telecom_mcp.adapters.idempotency import (
    IdempotencyStore,
    ReservationState,
    fingerprint,
    scoped_key,
)
from telecom_mcp.adapters.reliability import CircuitBreaker, RetryPolicy, call_with_reliability
from telecom_mcp.domain.errors import (
    BackendTimeoutError,
    ErrorEnvelope,
    GuardrailBlockedError,
    InternalError,
    OverloadedError,
    RateLimitedError,
    TelecomMCPError,
)
from telecom_mcp.domain.ports import Clock, Jitter
from telecom_mcp.domain.schemas import ToolOutput
from telecom_mcp.domain.tools import ToolSpec
from telecom_mcp.guardrails.decision import GuardrailViolation
from telecom_mcp.guardrails.pipeline import GuardedCall, GuardrailPipeline
from telecom_mcp.guardrails.policy import GuardrailPolicy
from telecom_mcp.observability.logging import get_logger, request_context
from telecom_mcp.observability.metrics import Metrics
from telecom_mcp.observability.redaction import Redactor
from telecom_mcp.observability.tracing import NullTracer, Span, Tracer
from telecom_mcp.security.audit import AuditLog, Decision, Outcome
from telecom_mcp.security.authorization import (
    AuthorizationDeniedError,
    AuthorizedCall,
    Authorizer,
)
from telecom_mcp.security.identity import ToolRequest

logger = get_logger(__name__)

#: Told to a caller whose identical request is still running. Retryable by design.
IN_PROGRESS_MESSAGE = "An identical request is still being processed; retry shortly."

#: One span name for every tool call. The tool goes in an attribute rather than in the
#: name: a span name that varies per tool splits one operation into eight in every
#: latency view a backend offers, and none of the eight is the number anybody wanted.
SPAN_NAME = "execute_tool"


@dataclass(frozen=True, slots=True)
class ToolResult:
    """What the transport hands back. Exactly one of the two fields is set."""

    output: dict[str, Any] | None = None
    error: ErrorEnvelope | None = None
    deduplicated: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None


class ToolExecutor:
    """Wires the kernel, the store, the reliability layer and the audit trail together."""

    def __init__(
        self,
        *,
        authorizer: Authorizer,
        backend: TelecomBackend,
        idempotency: IdempotencyStore,
        audit: AuditLog,
        metrics: Metrics,
        redactor: Redactor,
        clock: Clock,
        jitter: Jitter,
        retry_policy: RetryPolicy,
        breaker: CircuitBreaker,
        guardrails: GuardrailPipeline | None = None,
        tracer: Tracer | None = None,
        max_concurrent_calls: int = 100,
        tool_timeout_s: float = 10.0,
    ) -> None:
        self._authorizer = authorizer
        self._backend = backend
        self._idempotency = idempotency
        self._audit = audit
        self._metrics = metrics
        self._redactor = redactor
        self._clock = clock
        self._jitter = jitter
        self._retry_policy = retry_policy
        self._breaker = breaker
        self._semaphore = asyncio.Semaphore(max_concurrent_calls)
        self._tool_timeout_s = tool_timeout_s
        # A control with an off switch defaults to on. An executor built without a
        # pipeline gets the strict policy rather than no policy.
        self._guardrails = guardrails or GuardrailPipeline(GuardrailPolicy(), clock)
        # Tracing defaults to off. The no-op tracer is free, so there is no branch
        # anywhere below deciding whether to open a span.
        self._tracer = tracer or NullTracer()

    @property
    def authorizer(self) -> Authorizer:
        return self._authorizer

    @property
    def guardrails(self) -> GuardrailPipeline:
        return self._guardrails

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Run one tool call. Never raises."""
        started = self._clock.monotonic()
        with (
            request_context(request.correlation_id, request.case_id),
            self._tracer.span(SPAN_NAME, **_span_attributes(request)) as span,
        ):
            try:
                call = await self._authorizer.authorize(request)
            except AuthorizationDeniedError as denied:
                _mark(span, "denied", str(denied.denial.error.code))
                return self._record_denial(request, denied, started)

            guarded = _guarded(call)
            decision = self._guardrails.check_input(guarded, reserve_budget=False)
            if decision.violation is not None:
                _mark(span, "guardrail_blocked", "guardrail_blocked")
                span.set_attribute("stage", str(decision.violation.stage))
                span.set_attribute("rule", decision.violation.rule)
                return self._record_guardrail_block(
                    call, decision.violation, started, executed=False
                )

            try:
                result = await self._execute_authorized(call, started, guarded)
            except TelecomMCPError as error:
                # Nothing happened, so a reserved action is given back rather than
                # counted against a customer who never got their write.
                _mark(span, "failed", str(error.code))
                return self._record_failure(call, error, started)
            except Exception:
                # The message is deliberately dropped: an unexpected exception is the
                # most likely thing to carry something that must not be shown.
                _mark(span, "failed", "internal_error")
                logger.exception("tool_call_crashed", tool=call.spec.name)
                return self._record_failure(call, InternalError(operation=call.spec.name), started)

            if result.error is not None:
                # The output guardrail refused after the work was done.
                _mark(span, "guardrail_blocked", str(result.error.code))
            else:
                span.set_attribute("outcome", "ok")
                span.set_attribute("deduplicated", result.deduplicated)
            return result

    # --- the happy path -------------------------------------------------------------

    async def _execute_authorized(
        self, call: AuthorizedCall, started: float, guarded: GuardedCall
    ) -> ToolResult:
        spec = call.spec
        key: str | None = None

        if spec.requires_idempotency_key:
            key, replayed = await self._reserve(call)
            if replayed is not None:
                return replayed

        executed = False
        try:
            decision = self._guardrails.check_budget(guarded)
            if decision.violation is not None:
                if key is not None:
                    await asyncio.shield(self._idempotency.release(key))
                return self._record_guardrail_block(
                    call, decision.violation, started, executed=False
                )
            output = await self._admit_and_run(call)
            executed = True
            payload = self._project(output)
            if key is not None:
                await self._idempotency.complete(key, payload)
        except BaseException as error:
            # Timeout/cancellation may happen after a write commits. Retain its budget;
            # the middleware deduplicates retries using the forwarded key.
            if not executed and not isinstance(
                error, (BackendTimeoutError, asyncio.CancelledError)
            ):
                self._guardrails.release(guarded)
            if key is not None:
                await asyncio.shield(self._idempotency.release(key))
            raise

        decision = self._guardrails.check_output(payload)
        if decision.violation is not None:
            # executed=True is the whole point of this record: the write landed and
            # the caller was not told what it produced.
            return self._record_guardrail_block(call, decision.violation, started, executed=True)

        self._record_success(call, started, deduplicated=False)
        return ToolResult(output=payload)

    async def _reserve(self, call: AuthorizedCall) -> tuple[str, ToolResult | None]:
        arguments = call.arguments.model_dump(mode="json")
        idempotency_key = str(arguments["idempotency_key"])
        key = scoped_key(call.identity.tenant_id, call.cx_id, call.spec.name, idempotency_key)
        request_hash = fingerprint(
            call.identity.tenant_id,
            call.cx_id,
            call.spec.name,
            {name: value for name, value in arguments.items() if name != "idempotency_key"},
        )
        reservation = await self._idempotency.reserve(key, request_hash)

        if reservation.state is ReservationState.COMPLETED and reservation.result is not None:
            replay = dict(reservation.result)
            replay["deduplicated"] = True
            # A stored result is replayed through the same output guardrail as a fresh
            # one. A payload that was safe to store is not automatically safe to return
            # under a policy that has since been tightened.
            decision = self._guardrails.check_output(replay)
            if decision.violation is not None:
                blocked = self._record_guardrail_block(
                    call, decision.violation, self._clock.monotonic(), executed=True
                )
                return key, blocked
            self._record_success(call, self._clock.monotonic(), deduplicated=True)
            return key, ToolResult(output=replay, deduplicated=True)

        if reservation.state is ReservationState.IN_PROGRESS:
            error = RateLimitedError(operation=call.spec.name)
            error.public_message = IN_PROGRESS_MESSAGE
            raise error

        return key, None

    async def _admit_and_run(self, call: AuthorizedCall) -> ToolOutput:
        if self._semaphore.locked():
            self._metrics.increment("tool_calls_total", tool=call.spec.name, outcome="shed")
        try:
            # Shedding beats queuing: a voice case has a five-minute budget, so a fast
            # refusal the agent can act on beats an answer that arrives too late.
            await asyncio.wait_for(self._semaphore.acquire(), timeout=self._tool_timeout_s / 4)
        except TimeoutError as exc:
            raise OverloadedError(operation=call.spec.name) from exc

        try:
            return await call_with_reliability(
                lambda: self._invoke(call),
                policy=self._retry_policy,
                retry_safe=call.spec.retry_safe,
                timeout_s=min(call.spec.timeout_s, self._tool_timeout_s),
                clock=self._clock,
                jitter=self._jitter,
                breaker=self._breaker,
                on_attempt=lambda attempt: self._metrics.increment(
                    "backend_attempts_total", tool=call.spec.name, stage=str(attempt)
                ),
            )
        finally:
            self._semaphore.release()

    async def _invoke(self, call: AuthorizedCall) -> ToolOutput:
        """Call the backend with the caller's own identity in scope.

        The middleware authorizes the person, not this service, so the customer's token
        travels with the request. It is bound for the duration of this call only.
        """
        arguments = call.arguments.model_dump(mode="json")
        token = set_call(
            CallContext(
                token=call.raw_token,
                correlation_id=call.correlation_id,
                idempotency_key=(
                    str(arguments["idempotency_key"]) if "idempotency_key" in arguments else None
                ),
                case_id=call.case_id,
            )
        )
        try:
            method = getattr(self._backend, call.spec.name)
            result: ToolOutput = await method(call.identity.tenant_id, call.arguments)
            return result
        finally:
            reset_call(token)

    def _project(self, output: ToolOutput) -> dict[str, Any]:
        """Serialise and redact. ``in_logs=False``: a customer may see their own data."""
        payload: dict[str, Any] = output.model_dump(mode="json")
        redacted: dict[str, Any] = self._redactor.redact(payload, in_logs=False)
        return redacted

    # --- recording ------------------------------------------------------------------

    def _record_denial(
        self, request: ToolRequest, denied: AuthorizationDeniedError, started: float
    ) -> ToolResult:
        denial = denied.denial
        self._metrics.increment(
            "tool_calls_total",
            tool=request.tool_name if len(request.tool_name) < 64 else "unknown",
            outcome="denied",
            code=str(denial.error.code),
        )
        self._audit.record(
            tool=request.tool_name,
            decision=Decision.REJECTED,
            outcome=Outcome.NOT_EXECUTED,
            correlation_id=request.correlation_id,
            case_id=request.case_id,
            authorization_result=f"denied at {denial.stage}",
            action_requested=request.arguments,
            cx_id=_argument_cx_id(request),
            failure_reason=denial.reason,
            duration_ms=(self._clock.monotonic() - started) * 1000,
            contract_version=request.contract_version,
            extra={"stage": str(denial.stage)},
        )
        logger.warning(
            "tool_call_denied",
            tool=request.tool_name,
            stage=str(denial.stage),
            code=str(denial.error.code),
        )
        return ToolResult(error=denial.error.envelope(request.correlation_id))

    def _record_guardrail_block(
        self,
        call: AuthorizedCall,
        violation: GuardrailViolation,
        started: float,
        *,
        executed: bool,
    ) -> ToolResult:
        """Record one guardrail refusal, on the way in or on the way out.

        ``executed`` is the difference that matters to whoever reads the record later:
        an input refusal means nothing happened, and an output refusal means the write
        landed and the caller was not told what it produced.
        """
        duration_ms = (self._clock.monotonic() - started) * 1000
        error = GuardrailBlockedError(
            str(violation),
            operation=call.spec.name,
            stage=str(violation.stage),
            rule=violation.rule,
        )
        # The rule name is deliberately not a metric label: rules are added often and
        # a label whose value set grows with the code is how a series count explodes.
        self._metrics.increment(
            "tool_calls_total",
            tool=call.spec.name,
            outcome="guardrail_blocked",
            code=str(error.code),
        )
        self._metrics.increment(
            "guardrail_decisions_total",
            tool=call.spec.name,
            stage=str(violation.stage),
            outcome="blocked",
        )
        self._audit.record(
            tool=call.spec.name,
            decision=Decision.REJECTED if not executed else Decision.ACCEPTED,
            outcome=Outcome.NOT_EXECUTED if not executed else Outcome.FAILURE,
            correlation_id=call.correlation_id,
            case_id=call.case_id,
            authorization_result="allowed",
            action_requested=call.arguments.model_dump(mode="json"),
            cx_id=call.cx_id,
            tenant_id=call.identity.tenant_id,
            role=str(call.identity.role),
            action_executed=executed,
            failure_reason=violation.reason,
            duration_ms=duration_ms,
            extra={"guardrail_stage": str(violation.stage), "guardrail_rule": violation.rule},
        )
        logger.warning(
            "tool_call_guardrail_blocked",
            tool=call.spec.name,
            stage=str(violation.stage),
            rule=violation.rule,
            executed=executed,
        )
        return ToolResult(error=error.envelope(call.correlation_id))

    def _record_success(self, call: AuthorizedCall, started: float, *, deduplicated: bool) -> None:
        outcome = Outcome.DEDUPLICATED if deduplicated else Outcome.SUCCESS
        duration_ms = (self._clock.monotonic() - started) * 1000
        self._metrics.increment(
            "tool_calls_total",
            tool=call.spec.name,
            outcome="deduplicated" if deduplicated else "ok",
        )
        self._metrics.observe("tool_duration_seconds", duration_ms / 1000, tool=call.spec.name)
        self._audit.record(
            tool=call.spec.name,
            decision=Decision.ACCEPTED,
            outcome=outcome,
            correlation_id=call.correlation_id,
            case_id=call.case_id,
            authorization_result="allowed",
            approval_result=(
                "pending_supervisor" if call.spec.requires_human_approval else "not_required"
            ),
            action_requested=call.arguments.model_dump(mode="json"),
            cx_id=call.cx_id,
            tenant_id=call.identity.tenant_id,
            role=str(call.identity.role),
            action_executed=not deduplicated,
            duration_ms=duration_ms,
        )
        logger.info("tool_call_completed", tool=call.spec.name, deduplicated=deduplicated)

    def _record_failure(
        self, call: AuthorizedCall, error: TelecomMCPError, started: float
    ) -> ToolResult:
        duration_ms = (self._clock.monotonic() - started) * 1000
        self._metrics.increment(
            "tool_calls_total", tool=call.spec.name, outcome="failed", code=str(error.code)
        )
        self._audit.record(
            tool=call.spec.name,
            decision=Decision.ACCEPTED,
            outcome=Outcome.FAILURE,
            correlation_id=call.correlation_id,
            case_id=call.case_id,
            authorization_result="allowed",
            action_requested=call.arguments.model_dump(mode="json"),
            cx_id=call.cx_id,
            tenant_id=call.identity.tenant_id,
            role=str(call.identity.role),
            action_executed=False,
            failure_reason=str(error.code),
            duration_ms=duration_ms,
        )
        logger.error("tool_call_failed", tool=call.spec.name, code=str(error.code))
        return ToolResult(error=error.envelope(call.correlation_id))


def _span_attributes(request: ToolRequest) -> dict[str, str | int | float | bool]:
    """What a span may carry about a request before it has been authorized.

    The tool name is caller-supplied at this point, so a hostile one is replaced rather
    than propagated: an unbounded span attribute is the tracing bill's version of an
    unbounded metric label.
    """
    attributes: dict[str, str | int | float | bool] = {
        "tool": request.tool_name if len(request.tool_name) < 64 else "unknown",
        "correlation_id": request.correlation_id,
        "contract_version": request.contract_version,
    }
    if request.case_id:
        attributes["case_id"] = request.case_id
    return attributes


def _mark(span: Span, outcome: str, code: str) -> None:
    """Record how a call ended on its span, without the message that came with it."""
    span.set_attribute("outcome", outcome)
    span.record_failure(code)


def _guarded(call: AuthorizedCall) -> GuardedCall:
    """Project an authorized call down to what a guardrail is allowed to see.

    The token is dropped here on purpose. A guardrail has no use for a credential, and
    the cheapest way to guarantee it never logs one is to never hand it one.
    """
    return GuardedCall(
        spec=call.spec,
        arguments=call.arguments.model_dump(mode="json"),
        tenant_id=call.identity.tenant_id,
        subject=call.identity.subject,
        case_id=call.case_id,
    )


def _argument_cx_id(request: ToolRequest) -> str | None:
    value = request.arguments.get("cx_id")
    return value if isinstance(value, str) and value else None


def visible_tools(scopes: frozenset[Any], specs: tuple[ToolSpec, ...]) -> list[ToolSpec]:
    """Only the tools this identity may actually call.

    Filtering the listing is a security control and a cost control at once: a caller
    cannot discover a tool it may not use, and the model is not charged for carrying
    schemas it can never invoke.
    """
    return [spec for spec in specs if spec.required_scope in scopes]
