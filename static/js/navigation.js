(() => {
    const header = document.querySelector('.site-header-inner');
    const toggle = document.querySelector('#site-menu-toggle');
    const links = document.querySelector('#site-links');
    if (!header || !toggle || !links) return;

    const setOpen = (open) => {
        toggle.setAttribute('aria-expanded', String(open));
        links.hidden = !open;
    };

    // Keep the links available by default when JavaScript is unavailable.
    toggle.hidden = false;
    setOpen(false);

    toggle.addEventListener('click', () => {
        setOpen(toggle.getAttribute('aria-expanded') !== 'true');
    });

    links.addEventListener('click', (event) => {
        if (event.target.closest('a')) setOpen(false);
    });

    document.addEventListener('click', (event) => {
        if (!header.contains(event.target) && !links.hidden) setOpen(false);
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && !links.hidden) {
            setOpen(false);
            toggle.focus();
        }
    });
})();
