(() => {
    const toolbar = document.querySelector('.workspace-toolbar');
    const actionPanel = document.querySelector('#workspace-actions-panel');
    const helpToggle = document.querySelector('#workspace-help-toggle');
    const moreToggle = document.querySelector('#workspace-more-toggle');
    const saveToggle = document.querySelector('#workspace-menu-toggle');
    const openToggle = document.querySelector('#workspace-open-toggle');
    const saveButton = document.querySelector('#workspace-save');
    const clearButton = document.querySelector('#clear-source');
    const authDialog = document.querySelector('#workspace-auth-dialog');
    const authClose = document.querySelector('#workspace-auth-close');
    const authDismiss = document.querySelector('#workspace-auth-dismiss');
    const authSignIn = document.querySelector('#workspace-auth-signin');
    if (!toolbar || !actionPanel || !saveToggle || !openToggle || !authDialog) return;

    let menuTrigger = null;
    let authReturnFocus = null;

    const authenticated = () => saveButton?.dataset.authenticated === 'true';
    const loginUrl = () => {
        const next = window.location.pathname + window.location.search;
        return (saveButton?.dataset.loginUrl || authSignIn.href)
            + '?next=' + encodeURIComponent(next);
    };
    const setActionMenu = (open, trigger = menuTrigger, restoreFocus = true) => {
        // Change the panel state directly; the trigger is only an input to this state change.
        actionPanel.hidden = !open;
        [helpToggle, moreToggle].filter(Boolean).forEach(button => {
            button.setAttribute('aria-expanded', String(open));
        });
        if (open) {
            menuTrigger = trigger;
            const first = [...actionPanel.querySelectorAll('button:not([hidden]), a[href]')].find(item => item.getClientRects().length);
            first?.focus({preventScroll: true});
        } else {
            const returnTarget = trigger || menuTrigger;
            menuTrigger = null;
            if (restoreFocus && returnTarget?.isConnected) {
                returnTarget.focus({preventScroll: true});
            }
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

    // Handle the toolbar triggers at document capture level so another bubbling
    // listener cannot prevent the menu state transition.
    document.addEventListener('click', event => {
        const trigger = event.target.closest('#workspace-help-toggle, #workspace-more-toggle');
        if (!trigger) return;
        event.preventDefault();
        event.stopPropagation();
        setActionMenu(actionPanel.hidden, trigger);
    }, true);

    actionPanel.addEventListener('click', event => {
        const action = event.target.closest('[data-workspace-action]');
        if (action) {
            event.preventDefault();
            setActionMenu(false);
            if (action.dataset.workspaceAction === 'save') saveToggle.click();
            if (action.dataset.workspaceAction === 'open') openToggle.click();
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

    // Close on the first pointer interaction outside the panel and its triggers.
    // Do not steal focus from the control the user clicked.
    document.addEventListener('pointerdown', event => {
        if (!actionPanel.hidden
            && !event.target.closest('#workspace-actions-panel, #workspace-help-toggle, #workspace-more-toggle')) {
            setActionMenu(false, null, false);
        }
    }, true);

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
    openToggle.addEventListener('click', requireAuthentication, true);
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