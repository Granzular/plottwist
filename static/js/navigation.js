(() => {
    const header = document.querySelector('.site-header-inner');
    const toggle = document.querySelector('#site-menu-toggle');
    const links = document.querySelector('#site-links');
    if (!header || !toggle || !links) return;

    const desktop = window.matchMedia('(min-width: 768px)');
    const setOpen = (open) => {
        toggle.setAttribute('aria-expanded', String(open));
        links.hidden = !desktop.matches && !open;
    };
    const syncLayout = () => {
        header.classList.add('js-ready');
        toggle.hidden = desktop.matches;
        setOpen(desktop.matches);
    };

    toggle.addEventListener('click', () => {
        if (!desktop.matches) setOpen(toggle.getAttribute('aria-expanded') !== 'true');
    });
    links.addEventListener('click', (event) => {
        if (!desktop.matches && event.target.closest('a')) setOpen(false);
    });
    document.addEventListener('click', (event) => {
        if (!desktop.matches && !header.contains(event.target) && !links.hidden) setOpen(false);
    });
    document.addEventListener('keydown', (event) => {
        if (!desktop.matches && event.key === 'Escape' && !links.hidden) {
            setOpen(false);
            toggle.focus();
        }
    });
    if (desktop.addEventListener) desktop.addEventListener('change', syncLayout);
    else desktop.addListener(syncLayout);
    syncLayout();
})();