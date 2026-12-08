(() => {
    const key = 'plottwist-theme';
    const root = document.documentElement;
    const button = document.querySelector('#site-theme-toggle');
    const applyTheme = (theme) => {
        root.dataset.theme = theme;
        if (!button) return;
        const next = theme === 'dark' ? 'light' : 'dark';
        button.setAttribute('aria-label', 'Switch to ' + next + ' mode');
        button.setAttribute('title', 'Switch to ' + next + ' mode');
    };
    const currentTheme = () => root.dataset.theme === 'dark' ? 'dark' : 'light';

    if (button) {
        applyTheme(currentTheme());
        button.addEventListener('click', () => {
            const next = currentTheme() === 'dark' ? 'light' : 'dark';
            applyTheme(next);
            try { localStorage.setItem(key, next); } catch (_) {}
        });
    }
    window.addEventListener('storage', (event) => {
        if (event.key === key && (event.newValue === 'light' || event.newValue === 'dark')) {
            applyTheme(event.newValue);
        }
    });
})();