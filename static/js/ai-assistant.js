(() => {
    const trigger = document.querySelector('#ai-assistant-toggle');
    const modal = document.querySelector('#ai-assistant-modal');
    if (!trigger || !modal) return;

    const dialog = modal.querySelector('[role="dialog"]');
    const question = modal.querySelector('#ai-assistant-question');
    const submit = modal.querySelector('#ai-assistant-generate');
    const status = modal.querySelector('#ai-assistant-status');
    const result = modal.querySelector('#ai-assistant-result');
    const code = modal.querySelector('#ai-assistant-code');
    const explanation = modal.querySelector('#ai-assistant-explanation');
    const notes = modal.querySelector('#ai-assistant-notes');
    const transfer = modal.querySelector('#ai-assistant-transfer');
    const auth = modal.querySelector('#ai-assistant-auth');
    const content = modal.querySelector('#ai-assistant-content');
    const csrf = document.querySelector('#run-form [name="csrfmiddlewaretoken"]')?.value || '';
    const authenticated = trigger.dataset.authenticated === 'true';
    const userId = trigger.dataset.userId || '';
    const loginUrl = trigger.dataset.loginUrl || '/account/login/';
    const stateUrl = trigger.dataset.stateUrl || '';
    const legacyStorageKey = userId ? `plottwist.ai-assistant.v1.${userId}` : '';
    const workspaceIdInput = document.querySelector('#workspace-id');
    let activeWorkspaceId = workspaceIdInput?.value || 'draft';
    const storageKeyFor = id => userId
        ? `plottwist.ai-assistant.v2.${userId}.${id || 'draft'}` : '';
    let storageKey = storageKeyFor(activeWorkspaceId);
    const maxQuestion = 8000;
    const maxCode = 24000;
    let returnFocus = null;
    const validState = value => value && typeof value === 'object'
        && Object.keys(value).sort().join(',') === 'question,solution,version'
        && value.version === 1
        && typeof value.question === 'string' && value.question.length <= maxQuestion
        && (value.solution === null || (
            value.solution && typeof value.solution === 'object'
            && Object.keys(value.solution).sort().join(',') === 'explanation,matlab_code,notes'
            && typeof value.solution.matlab_code === 'string' && value.solution.matlab_code.length <= maxCode
            && typeof value.solution.explanation === 'string' && value.solution.explanation.length <= 5000
            && Array.isArray(value.solution.notes) && value.solution.notes.length <= 8
            && value.solution.notes.every(note => typeof note === 'string' && note.length <= 500)
        ));

    let syncTimer = null;
    let syncSequence = 0;
    let syncQueue = Promise.resolve();
    const serverUrlFor = id => stateUrl && id && id !== 'draft'
        ? stateUrl.replace(/\/0\/assistant\/$/, '/' + String(id) + '/assistant/') : '';

    const sendServerState = (id, state) => {
        const save = async () => {
            const url = serverUrlFor(id);
            if (!url) return false;
            const response = await fetch(url, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Accept': 'application/json',
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf,
                },
                body: JSON.stringify({question: state.question, solution: state.solution}),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'Assistant state could not be saved.');
            return true;
        };
        const pending = syncQueue.then(save, save);
        syncQueue = pending.catch(() => {});
        return pending;
    };

    const scheduleServerSync = state => {
        const workspaceId = activeWorkspaceId;
        if (!serverUrlFor(workspaceId)) return;
        const sequence = ++syncSequence;
        window.clearTimeout(syncTimer);
        syncTimer = window.setTimeout(async () => {
            if (sequence !== syncSequence) return;
            try {
                await sendServerState(workspaceId, state);
            } catch {
                // Keep the local copy; the next interaction or workspace visit retries.
            }
        }, 400);
    };

    const persist = () => {
        if (!authenticated || !storageKey) return;
        const state = {
            version: 1,
            question: question.value,
            solution: currentSolution,
        };
        try { localStorage.setItem(storageKey, JSON.stringify(state)); } catch { /* Session remains usable. */ }
        scheduleServerSync(state);
    };

    let currentSolution = null;
    const clearSolution = () => {
        currentSolution = null;
        result.hidden = true;
        code.textContent = '';
        code.classList.remove('hljs');
        delete code.dataset.highlighted;
        explanation.textContent = '';
        notes.replaceChildren();
        transfer.disabled = true;
    };

    const renderSolution = solution => {
        currentSolution = solution;
        code.textContent = solution.matlab_code || 'No code was generated for this question.';
        code.classList.remove('hljs');
        delete code.dataset.highlighted;
        if (solution.matlab_code && window.hljs?.getLanguage('matlab')) {
            window.hljs.highlightElement(code);
        }
        explanation.textContent = solution.explanation;
        notes.replaceChildren();
        solution.notes.forEach(note => {
            const item = document.createElement('li');
            item.textContent = note;
            notes.append(item);
        });
        result.hidden = false;
        transfer.disabled = !solution.matlab_code;
    };

    const restore = () => {
        question.value = '';
        clearSolution();
        setStatus('');
        if (!authenticated || !storageKey) return;
        try {
            let raw = localStorage.getItem(storageKey);
            // Preserve the existing user-level assistant state as the unsaved workspace.
            if (!raw && activeWorkspaceId === 'draft' && legacyStorageKey) {
                raw = localStorage.getItem(legacyStorageKey);
                if (raw) {
                    localStorage.setItem(storageKey, raw);
                    localStorage.removeItem(legacyStorageKey);
                }
            }
            if (!raw) return;
            const parsed = JSON.parse(raw);
            if (!validState(parsed)) throw new Error('Invalid assistant state');
            question.value = parsed.question;
            if (parsed.solution) renderSolution(parsed.solution);
        } catch {
            try {
                localStorage.removeItem(storageKey);
                if (activeWorkspaceId === 'draft') localStorage.removeItem(legacyStorageKey);
            } catch { /* Ignore unavailable storage. */ }
            question.value = '';
            clearSolution();
        }
    };

    const applyServerState = state => {
        question.value = state.question || '';
        clearSolution();
        if (state.solution) renderSolution(state.solution);
        setStatus('');
    };

    const restoreServerState = async id => {
        const sequence = ++syncSequence;
        const url = serverUrlFor(id);
        if (!url) return;
        setStatus('Loading assistant state…');
        try {
            const response = await fetch(url, {credentials: 'same-origin', headers: {'Accept': 'application/json'}});
            if (!response.ok) throw new Error('Assistant state could not be loaded.');
            const data = await response.json();
            if (sequence !== syncSequence || activeWorkspaceId !== id) return;
            let state = {question: data.question || '', solution: data.solution || null};
            if (!data.exists) {
                // One-time migration of an existing browser-local workspace state.
                try {
                    const cached = JSON.parse(localStorage.getItem(storageKey) || 'null');
                    if (validState(cached)) {
                        state = {question: cached.question, solution: cached.solution};
                        await sendServerState(id, state);
                    }
                } catch { /* A missing or invalid local copy is not fatal. */ }
            }
            if (sequence !== syncSequence || activeWorkspaceId !== id) return;
            applyServerState(state);
            try {
                localStorage.setItem(storageKey, JSON.stringify({...state, version: 1}));
            } catch { /* Server remains authoritative for saved workspaces. */ }
        } catch (error) {
            if (sequence !== syncSequence || activeWorkspaceId !== id) return;
            // Preserve a usable cached state when the network is unavailable.
            restore();
            setStatus('Could not synchronize assistant state. Showing the saved browser copy.', 'error');
        }
    };

    document.addEventListener('plottwist:workspace-changed', async event => {
        if (!authenticated || !userId) return;
        const previousWorkspaceId = activeWorkspaceId;
        const previousState = {
            question: question.value,
            solution: currentSolution,
        };
        persist();
        if (previousWorkspaceId !== 'draft') {
            window.clearTimeout(syncTimer);
            try { await sendServerState(previousWorkspaceId, previousState); } catch {
                // The browser cache remains available if the outgoing sync fails.
            }
        }
        activeWorkspaceId = String(event.detail?.workspaceId || 'draft');
        storageKey = storageKeyFor(activeWorkspaceId);
        const action = event.detail?.action;
        if (action === 'save' && previousWorkspaceId === 'draft' && activeWorkspaceId !== 'draft') {
            try {
                await sendServerState(activeWorkspaceId, previousState);
                try {
                    localStorage.setItem(storageKey, JSON.stringify({...previousState, version: 1}));
                    localStorage.removeItem(storageKeyFor('draft'));
                } catch { /* Keep the server copy if browser storage is unavailable. */ }
                applyServerState(previousState);
            } catch {
                try { localStorage.setItem(storageKey, JSON.stringify({...previousState, version: 1})); } catch { /* Ignore storage errors. */ }
                setStatus('Assistant state is saved in this browser but could not reach the server.', 'error');
            }
            return;
        }
        if (action === 'restore' && activeWorkspaceId !== 'draft') {
            await restoreServerState(activeWorkspaceId);
            return;
        }
        restore();
    });

    const setStatus = (message, kind = 'info') => {
        status.textContent = message;
        status.dataset.kind = kind;
        status.hidden = !message;
    };

    const open = () => {
        returnFocus = document.activeElement;
        modal.hidden = false;
        document.documentElement.classList.add('overflow-hidden');
        if (authenticated) {
            auth.hidden = true;
            content.hidden = false;
            question.focus({preventScroll: true});
        } else {
            content.hidden = true;
            auth.hidden = false;
            const link = auth.querySelector('a');
            link.href = loginUrl + '?next=' + encodeURIComponent(window.location.pathname + window.location.search);
            link.focus({preventScroll: true});
        }
    };

    const close = () => {
        modal.hidden = true;
        document.documentElement.classList.remove('overflow-hidden');
        if (transferConfirmation) {
            transferConfirmation.hidden = true;
            transfer.hidden = false;
        }
        if (returnFocus?.isConnected) returnFocus.focus({preventScroll: true});
    };

    const focusable = () => [...dialog.querySelectorAll('button:not([disabled]):not([hidden]), textarea:not([disabled]):not([hidden]), a[href]:not([hidden])')]
        .filter(element => element.getClientRects().length);

    trigger.addEventListener('click', open);
    document.addEventListener('plottwist:open-ai-assistant', open);
    modal.querySelectorAll('[data-ai-assistant-close]').forEach(button => button.addEventListener('click', close));
    modal.addEventListener('click', event => { if (event.target === modal) close(); });
    document.addEventListener('keydown', event => {
        if (modal.hidden) return;
        if (event.key === 'Escape') {
            event.preventDefault();
            close();
        } else if (event.key === 'Tab') {
            const items = focusable();
            if (!items.length) return;
            if (event.shiftKey && document.activeElement === items[0]) {
                event.preventDefault(); items[items.length - 1].focus();
            } else if (!event.shiftKey && document.activeElement === items[items.length - 1]) {
                event.preventDefault(); items[0].focus();
            }
        }
    });

    question.addEventListener('input', () => {
        clearSolution();
        setStatus('');
        persist();
    });

    submit.addEventListener('click', async () => {
        const value = question.value.trim();
        if (!value) {
            setStatus('Enter a DSP question first.', 'error');
            question.focus();
            return;
        }
        if (value.length > maxQuestion) {
            setStatus('Keep the question under 8,000 characters.', 'error');
            return;
        }
        submit.disabled = true;
        submit.textContent = 'Generating…';
        question.disabled = true;
        setStatus('Generating a MATLAB solution…');
        persist();
        try {
            const response = await fetch(trigger.dataset.generateUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Accept': 'application/json',
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf,
                },
                body: JSON.stringify({question: value}),
            });
            if (!response.headers.get('Content-Type')?.includes('application/json')) {
                throw new Error(response.redirected
                    ? 'Your sign-in session may have expired. Refresh the page and sign in again.'
                    : 'The assistant returned an unreadable response. Try again.');
            }
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'The assistant could not complete the request.');
            if (typeof data.matlab_code !== 'string' || typeof data.explanation !== 'string'
                    || !Array.isArray(data.notes)) throw new Error('The assistant returned an invalid response.');
            renderSolution(data);
            persist();
            setStatus(data.matlab_code ? 'Solution generated. Review it before using it in the workspace.' : 'No executable code was generated for this question.', 'success');
            if (!modal.hidden) result.scrollIntoView({block: 'nearest', behavior: 'smooth'});
        } catch (error) {
            setStatus(error.message || 'The request failed. Try again.', 'error');
        } finally {
            submit.disabled = false;
            submit.textContent = 'Generate solution';
            question.disabled = false;
        }
    });

    const transferConfirmation = modal.querySelector('#ai-assistant-transfer-confirmation');
    const confirmTransfer = modal.querySelector('#ai-assistant-confirm-transfer');
    const cancelTransfer = modal.querySelector('#ai-assistant-cancel-transfer');

    transfer.addEventListener('click', () => {
        if (!currentSolution?.matlab_code) return;
        transferConfirmation.hidden = false;
        transfer.hidden = true;
        confirmTransfer.focus();
    });

    cancelTransfer.addEventListener('click', () => {
        transferConfirmation.hidden = true;
        transfer.hidden = false;
        transfer.focus();
    });

    confirmTransfer.addEventListener('click', () => {
        if (!currentSolution?.matlab_code) return;
        const source = currentSolution.matlab_code;
        close();
        window.dispatchEvent(new CustomEvent('plottwist:replace-matlab-source', {
            detail: {source},
        }));
        transferConfirmation.hidden = true;
        transfer.hidden = false;
    });

    restore();
})();
