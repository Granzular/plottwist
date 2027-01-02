(() => {
    const form = document.querySelector('#run-form');
    const toggle = document.querySelector('#native-transpiler-toggle');
    if (!form || !toggle) return;

    // Keep the action derived from the original endpoint so repeated toggles
    // cannot retain stale query parameters.
    const baseAction = new URL(form.action, window.location.href);
    baseAction.searchParams.delete('engine');

    const updateEngine = () => {
        const action = new URL(baseAction.href);
        if (toggle.checked) action.searchParams.set('engine', 'native');
        form.action = action.href;
    };

    // The input event updates immediately for pointer, keyboard and assistive
    // technology interactions. Change remains as a compatibility fallback.
    toggle.addEventListener('input', updateEngine);
    toggle.addEventListener('change', updateEngine);

    // Groq remains the default. Native is an explicit, page-local opt-in.
    updateEngine();
})();
