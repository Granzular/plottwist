(() => {
    const toolbar = document.querySelector('.workspace-toolbar');
    const actionPanel = document.querySelector('#workspace-actions-panel');
    const helpToggle = document.querySelector('#workspace-help-toggle');
    const moreToggle = document.querySelector('#workspace-more-toggle');
    const saveToggle = document.querySelector('#workspace-menu-toggle');
    const mobileActions = document.querySelector('.workspace-mobile-actions');
    const assistant = document.querySelector('#ai-assistant-toggle');
    const labs = document.querySelector('#workspace-labs-toolbar-link');
    const assistantSlot = document.querySelector('#ai-assistant-toolbar-slot');
    const labsSlot = document.querySelector('#workspace-labs-toolbar-slot');
    const saveButton = document.querySelector('#workspace-save');
    const clearButton = document.querySelector('#clear-source');
    const authDialog = document.querySelector('#workspace-auth-dialog');
    const authClose = document.querySelector('#workspace-auth-close');
    const authDismiss = document.querySelector('#workspace-auth-dismiss');
    const authSignIn = document.querySelector('#workspace-auth-signin');
    if (!toolbar || !actionPanel || !saveToggle || !authDialog) return;

    let menuTrigger = null;

    // Move the actual toolbar controls between desktop and mobile locations.
    // This keeps exactly one Assistant button and one Labs link in the DOM.
    const mobileLayout = window.matchMedia('(max-width: 767px)');
    const placeWorkspaceTools = () => {
        if (!assistant || !labs || !assistantSlot || !labsSlot || !mobileActions) return;
        if (mobileLayout.matches) {
            mobileActions.insertBefore(assistant, mobileActions.querySelector('[data-workspace-action="clear"]'));
            mobileActions.insertBefore(labs, mobileActions.querySelector('.workspace-menu-divider'));
        } else {
            assistantSlot.after(assistant);
            labsSlot.after(labs);
        }
    };
    placeWorkspaceTools();
    mobileLayout.addEventListener('change', placeWorkspaceTools);
    let authReturnFocus = null;

    const authenticated = () => saveButton?.dataset.authenticated === 'true';
    const loginUrl = () => {
        const next = window.location.pathname + window.location.search;
        return (saveButton?.dataset.loginUrl || authSignIn.href)
            + '?next=' + encodeURIComponent(next);
    };
    const setActionMenu = (open, trigger = menuTrigger) => {
        actionPanel.hidden = !open;
        [helpToggle, moreToggle].filter(Boolean).forEach(button => {
            button.setAttribute('aria-expanded', String(open));
        });
        if (open) {
            menuTrigger = trigger;
            const first = [...actionPanel.querySelectorAll('button:not([hidden]), a[href]')].find(item => item.getClientRects().length);
            first?.focus({preventScroll: true});
        } else if (trigger?.isConnected) {
            trigger.focus({preventScroll: true});
            menuTrigger = null;
        }
    };
    const openAuthDialog = (returnFocus = document.activeElement) => {
        setActionMenu(false);
        authReturnFocus = returnFocus;
        authSignIn.href = loginUrl();
        authDialog.hidden = false;
        document.documentElement.classList.add('overflow-hidden');
        authDismiss.focus({preventScroll: true});
    };
    const closeAuthDialog = () => {
        authDialog.hidden = true;
        document.documentElement.classList.remove('overflow-hidden');
        const target = authReturnFocus?.isConnected && authReturnFocus.getClientRects().length
            ? authReturnFocus : (moreToggle && moreToggle.getClientRects().length ? moreToggle : saveToggle);
        target.focus({preventScroll: true});
    };

    [helpToggle, moreToggle].filter(Boolean).forEach(button => {
        button.addEventListener('click', () => {
            const opening = actionPanel.hidden;
            setActionMenu(opening, button);
        });
    });

    actionPanel.addEventListener('click', event => {
        const action = event.target.closest('[data-workspace-action]');
        if (action) {
            event.preventDefault();
            setActionMenu(false);
            if (action.dataset.workspaceAction === 'save') saveToggle.click();
            if (action.dataset.workspaceAction === 'clear') clearButton?.click();
            if (action.dataset.workspaceAction === 'ai-assistant') {
                document.dispatchEvent(new Event('plottwist:open-ai-assistant'));
            }
            return;
        }
        if (event.target.closest('#tour-replay')) {
            actionPanel.hidden = true;
            [helpToggle, moreToggle].filter(Boolean).forEach(button => button.setAttribute('aria-expanded', 'false'));
            menuTrigger = null;
            return;
        }
        if (event.target.closest('a[href]')) setActionMenu(false);
    });

    document.addEventListener('click', event => {
        if (!actionPanel.hidden && !event.target.closest('#workspace-actions-panel, #workspace-help-toggle, #workspace-more-toggle')) {
            setActionMenu(false);
        }
    });

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !actionPanel.hidden) {
            event.preventDefault();
            setActionMenu(false);
        }
        if (event.key === 'Escape' && !authDialog.hidden) {
            event.preventDefault();
            closeAuthDialog();
        }
        if (event.key !== 'Tab' || actionPanel.hidden) return;
        const focusable = [...actionPanel.querySelectorAll('button:not([hidden]), a[href]')].filter(item => item.getClientRects().length);
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    });

    const requireAuthentication = event => {
        if (authenticated()) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        openAuthDialog(event.currentTarget);
    };
    saveToggle.addEventListener('click', requireAuthentication, true);
    saveButton?.addEventListener('click', requireAuthentication, true);

    authClose.addEventListener('click', closeAuthDialog);
    authDismiss.addEventListener('click', closeAuthDialog);
    authDialog.addEventListener('click', event => {
        if (event.target === authDialog) closeAuthDialog();
    });
    authDialog.addEventListener('keydown', event => {
        if (event.key !== 'Tab') return;
        const focusable = [...authDialog.querySelectorAll('button:not([disabled]), a[href]')];
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    });
})();