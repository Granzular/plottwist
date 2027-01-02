(() => {
    const form = document.querySelector('#run-form');
    const toggle = document.querySelector('#native-transpiler-toggle');
    if (!form || !toggle) return;

    // Derive each request from the original endpoint so repeated toggles
    // cannot retain stale query parameters.
    const baseAction = new URL(form.action, window.location.href);
    baseAction.searchParams.delete('engine');

    const updateEngine = () => {
        const action = new URL(baseAction.href);
        if (toggle.checked) action.searchParams.set('engine', 'native');
        form.action = action.href;
    };

    // Checkbox activation changes checked state before click is dispatched.
    // Keep input/change listeners for keyboard and assistive-technology paths.
    toggle.addEventListener('click', updateEngine);
    toggle.addEventListener('input', updateEngine);
    toggle.addEventListener('change', updateEngine);

    // Groq remains the default. Native is an explicit, page-local opt-in.
    updateEngine();
})();
