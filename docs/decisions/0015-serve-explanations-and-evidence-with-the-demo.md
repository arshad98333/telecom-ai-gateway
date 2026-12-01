# 15. Serve explanations and evaluation evidence with the demo

## Context

The portfolio must explain telecom workflows to nontechnical visitors and expose
reviewable engineering evidence. Tool contract tests alone cannot establish an
agent's tool-selection accuracy. A public model trigger would also expose the
owner to unbounded provider spending.

## Decision

Serve a static documentation guide at `/docs` from the demo-only HTTP application.
Use accessible HTML diagrams, a glossary and concrete X-versus-Y tradeoffs. Diagram
the deployed synthetic mode separately from the middleware/MongoDB integration path.
No external script/CDN is needed to view the diagrams.

Publish six deterministic evaluation dimensions with individual expected/actual
evidence. Run paid model evaluations only through an explicit offline CLI, against
synthetic data and the real MCP HTTP stack. Package the reviewed, dated JSON report
with the demo. Separate exact tool-plan matching, argument checks and requested
outcomes; an extra permitted read must not masquerade as a failed business action.

## Alternatives considered

A separate documentation service adds an independent deployment, origin and build
pipeline for a small guide. A Markdown renderer with external diagrams adds runtime
dependencies. Static assets in the existing image are sufficient here, although a
larger guide may eventually need a documentation generator and versioned navigation.

A single green percentage conceals what was tested. Public on-demand LLM runs add
cost, credentials and abuse controls that the interactive gateway demo does not need.

## Consequences

Documentation and evidence ship with the same image and rollback together. Model
results are a snapshot, not continuously fresh. Their model, prompt dataset hash,
grader version, date, sample size, calls and limitations must remain visible.
Content changes require rebuilding the image. This decision does not add docs or
public demo credentials to production/staging profiles.

## Status

Accepted.
