(() => {
    const form = document.querySelector('#run-form');
    const toggle = document.querySelector('#native-transpiler-toggle');
    if (!form || !toggle) return;

    const baseAction = new URL(form.action, window.location.href);
    baseAction.searchParams.delete('engine');

    const updateEngine = () => {
        const action = new URL(baseAction.href);
        if (toggle.checked) action.searchParams.set('engine', 'native');
        form.action = action.href;
    };

    toggle.addEventListener('change', updateEngine);

    // Groq remains the default. Native is an explicit, page-local opt-in.
    updateEngine();
})();
