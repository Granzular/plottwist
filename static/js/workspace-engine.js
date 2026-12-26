(() => {
    const form = document.querySelector('#run-form');
    if (!form) return;

    const baseAction = new URL(form.action, window.location.href);
    baseAction.searchParams.delete('engine');
    const controls = [...document.querySelectorAll('[data-translation-engine]')];

    const selectEngine = (engine) => {
        if (!['groq', 'native'].includes(engine)) return;
        const action = new URL(baseAction.href);
        if (engine !== 'groq') action.searchParams.set('engine', engine);
        form.action = action.href;

        controls.forEach((control) => {
            control.setAttribute(
                'aria-pressed',
                String(control.dataset.translationEngine === engine),
            );
        });
    };

    controls.forEach((control) => {
        control.addEventListener('click', () => {
            if (!control.disabled) selectEngine(control.dataset.translationEngine);
        });
    });

    // Engine selection is temporary page state. Groq remains the default.
    selectEngine('groq');
})();
