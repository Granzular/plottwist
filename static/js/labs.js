(() => {
    const choices = [...document.querySelectorAll("[data-lab-choice]")];
    const status = document.querySelector("#lab-selection-status");
    if (!choices.length || !status) return;

    const descriptions = {
        generation: "Generation of Basic Signals selected. The experiment covers impulse, step, ramp, sine, cosine, exponential, and square signals.",
        operations: "Operations on Discrete-Time Signals selected. The experiment covers amplitude scaling and shifting, addition, subtraction, multiplication, time shifting, reversal, and integer-factor time scaling.",
        visualisation: "Visualisation and Representation of Signals selected. The experiment covers continuous-time line plots, discrete-time stem plots, and compatible signal overlays."
    };

    choices.forEach((choice) => {
        const button = choice.querySelector("[data-select-lab]");
        if (!button) return;
        button.addEventListener("click", () => {
            const selected = button.dataset.selectLab;
            choices.forEach((item) => {
                const active = item === choice;
                item.setAttribute("aria-current", active ? "true" : "false");
                const itemButton = item.querySelector("[data-select-lab]");
                if (itemButton) {
                    itemButton.setAttribute("aria-pressed", String(active));
                    itemButton.firstChild.textContent = active ? "Selected " : "Select experiment ";
                }
            });
            status.classList.add("is-selected");
            status.querySelector("span:last-child").textContent =
                descriptions[selected] + " The interactive experiment workspace is the next integration step.";
        });
    });
})();
