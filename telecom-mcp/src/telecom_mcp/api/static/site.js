"use strict";
// A small decorative response to a pointer; content and controls stay still.
const motionPreference = matchMedia("(prefers-reduced-motion: reduce)");
const finePointer = matchMedia("(pointer: fine)");
const hero = document.querySelector(".hero");
const signal = document.querySelector(".signal");
let motionFrame = 0;
function resetMotion() {
    cancelAnimationFrame(motionFrame);
    if (signal) signal.style.transform = "";
}
if (hero && signal) {
    hero.addEventListener("pointermove", (event) => {
        if (motionPreference.matches || !finePointer.matches) return;
        cancelAnimationFrame(motionFrame);
        const bounds = hero.getBoundingClientRect();
        const x = ((event.clientX - bounds.left) / bounds.width) * 8 - 4;
        const y = ((event.clientY - bounds.top) / bounds.height) * 8 - 4;
        motionFrame = requestAnimationFrame(() => {
            signal.style.transform = `translate(${x}px, ${y}px)`;
        });
    });
    hero.addEventListener("pointerleave", resetMotion);
    motionPreference.addEventListener("change", resetMotion);
    finePointer.addEventListener("change", resetMotion);
}
