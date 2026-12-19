(() => {
    const trigger = document.querySelector('#ai-assistant-toggle');
    const modal = document.querySelector('#ai-assistant-modal');
    if (!trigger || !modal) return;
    const dialog = modal.querySelector('[role="dialog"]');
    const question = modal.querySelector('#ai-assistant-question');
    const questionLabel = modal.querySelector('label[for="ai-assistant-question"]');
    const composerActions = modal.querySelector('.ai-assistant-actions');
    const composer = modal.querySelector('#ai-assistant-composer');
    const submit = modal.querySelector('#ai-assistant-generate');
    const status = modal.querySelector('#ai-assistant-status');
    const result = modal.querySelector('#ai-assistant-result');
    const code = modal.querySelector('#ai-assistant-code');
    const explanation = modal.querySelector('#ai-assistant-explanation');
    const notes = modal.querySelector('#ai-assistant-notes');
    const transfer = modal.querySelector('#ai-assistant-transfer');
    const auth = modal.querySelector('#ai-assistant-auth');
    const content = modal.querySelector('#ai-assistant-content');
    const transcript = modal.querySelector('#ai-assistant-transcript');
    const historyPanel = modal.querySelector('#ai-assistant-history');
    const currentView = modal.querySelector('#ai-assistant-current-view');
    const historyList = modal.querySelector('#ai-assistant-history-list');
    const historyStatus = modal.querySelector('#ai-assistant-history-status');
    const historyToggle = modal.querySelector('#ai-assistant-history-toggle');
    const historyBack = modal.querySelector('#ai-assistant-history-back');
    const readOnlyNotice = modal.querySelector('#ai-assistant-readonly');
    const loadWorkspaceButton = modal.querySelector('#ai-assistant-load-workspace');
    const threadCount = modal.querySelector('#ai-assistant-thread-count');
    let historicalWorkspaceId = null;
    const contextLabel = modal.querySelector('#ai-assistant-context');
    const csrf = document.querySelector('#run-form [name="csrfmiddlewaretoken"]')?.value || '';
    const authenticated = trigger.dataset.authenticated === 'true';
    const userId = trigger.dataset.userId || '';
    const loginUrl = trigger.dataset.loginUrl || '/account/login/';
    const stateUrl = trigger.dataset.stateUrl || '';
    const historyUrl = trigger.dataset.historyUrl || '';
    const detailUrl = trigger.dataset.conversationDetailUrl || '';
    const workspaceIdInput = document.querySelector('#workspace-id');
    let activeWorkspaceId = workspaceIdInput?.value || 'draft';
    const storageKeyFor = id => userId ? `plottwist.ai-assistant.messages.v1.${userId}.${id || 'draft'}` : '';
    const legacyStorageKeyFor = id => userId ? `plottwist.ai-assistant.v2.${userId}.${id || 'draft'}` : '';
    let storageKey = storageKeyFor(activeWorkspaceId);
    let messages = [];
    let currentSolution = null;
    let readOnly = false;
    let returnFocus = null;
    let closeTimer = null;
    let syncQueue = Promise.resolve();
    let restoreGeneration = 0;
    const serverUrlFor = id => stateUrl && id && id !== 'draft'
        ? stateUrl.replace('/0/assistant/', '/' + String(id) + '/assistant/') : '';
    const turnUrlFor = id => trigger.dataset.turnUrl && id && id !== 'draft'
        ? trigger.dataset.turnUrl.replace('/0/assistant/turn/', '/' + String(id) + '/assistant/turn/') : '';
    const setStatus = (message, kind = 'info') => {
        status.textContent = message;
        status.dataset.kind = kind;
        status.hidden = !message;
    };
    const request = async (url, options = {}) => {
        const response = await fetch(url, {
            credentials: 'same-origin',
            ...options,
            headers: {
                Accept: 'application/json',
                ...(options.body ? {'Content-Type': 'application/json', 'X-CSRFToken': csrf} : {}),
                ...(options.headers || {}),
            },
        });
        const data = await response.json();
        if (!response.ok) {
            const error = new Error(data.error || 'The request could not be completed.');
            error.data = data;
            throw error;
        }
        return data;
    };
    const queueSave = (id, message) => {
        const url = serverUrlFor(id);
        if (!url) return Promise.resolve();
        const save = () => request(url, {method: 'POST', body: JSON.stringify(message)});
        const pending = syncQueue.then(save, save);
        syncQueue = pending.catch(() => {});
        return pending;
    };
    const cacheMessagesFor = (key, items) => {
        if (!key) return;
        try { localStorage.setItem(key, JSON.stringify(items)); } catch { /* Browser storage is optional. */ }
    };
    const cacheMessages = () => cacheMessagesFor(storageKey, messages);
    const persistMessage = async message => {
        const targetWorkspaceId = activeWorkspaceId;
        const targetStorageKey = storageKey;
        messages.push(message);
        const targetMessages = [...messages];
        renderMessages();
        cacheMessagesFor(targetStorageKey, targetMessages);
        if (targetWorkspaceId === 'draft') return true;
        try {
            const saved = await queueSave(targetWorkspaceId, message);
            const targetIndex = targetMessages.indexOf(message);
            if (targetIndex >= 0 && saved.message) targetMessages[targetIndex] = saved.message;
            cacheMessagesFor(targetStorageKey, targetMessages);
            if (activeWorkspaceId !== targetWorkspaceId) return true;
            const index = messages.indexOf(message);
            if (index >= 0 && saved.message) messages[index] = saved.message;
            renderMessages();
            return true;
        } catch {
            if (activeWorkspaceId === targetWorkspaceId) {
                cacheMessages();
                setStatus('This message is kept in the browser but has not synchronized.', 'error');
            } else {
                cacheMessagesFor(targetStorageKey, targetMessages);
            }
            return false;
        }
    };
    const addCopyButton = (parent, value) => {
        if (!value) return;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'ai-assistant-copy-code';
        button.textContent = 'Copy MATLAB code';
        button.addEventListener('click', async () => {
            try {
                await navigator.clipboard.writeText(value);
                button.textContent = 'Copied';
                window.setTimeout(() => { button.textContent = 'Copy MATLAB code'; }, 1400);
            } catch { button.textContent = 'Copy unavailable'; }
        });
        parent.append(button);
    };
    const renderMessages = () => {
        transcript.replaceChildren();
        threadCount.textContent = messages.length + (messages.length === 1 ? ' message' : ' messages');
        messages.forEach(message => {
            const article = document.createElement('article');
            article.className = 'ai-assistant-message';
            article.dataset.role = message.role === 'user' ? 'user' : 'assistant';
            const heading = document.createElement('p');
            heading.className = 'ai-assistant-message-role';
            heading.textContent = message.role === 'user' ? 'You' : 'Assistant';
            const body = document.createElement('p');
            body.className = 'ai-assistant-message-content';
            body.textContent = message.content;
            article.append(heading, body);
            const solution = message.metadata?.response || message.metadata?.solution;
            if (solution) {
                const codeLabel = document.createElement('h4');
                codeLabel.className = 'pt-2 ai-assistant-message-role';
                codeLabel.textContent = 'MATLAB code';
                const pre = document.createElement('pre');
                pre.className = 'ai-assistant-message-code';
                const codeEl = document.createElement('code');
                codeEl.textContent = solution.matlab_code || '';
                if (!solution.matlab_code) codeLabel.hidden = true;
                if (!solution.matlab_code) pre.hidden = true;
                pre.append(codeEl);
                article.append(codeLabel, pre);
                addCopyButton(article, solution.matlab_code);
                if (!readOnly && solution.matlab_code) {
                    const useButton = document.createElement('button');
                    useButton.type = 'button';
                    useButton.className = 'ai-assistant-use-code';
                    useButton.textContent = 'Replace editor source';
                    useButton.addEventListener('click', () => {
                        currentSolution = solution;
                        transferConfirmation.hidden = false;
                        confirmTransfer.focus();
                    });
                    article.append(useButton);
                }
                if (solution.notes?.length) {
                    const noteList = document.createElement('ul');
                    noteList.className = 'list-disc space-y-1 pl-5 text-sm text-muted';
                    solution.notes.forEach(note => {
                        const li = document.createElement('li');
                        li.textContent = note;
                        noteList.append(li);
                    });
                    article.append(noteList);
                }
            }
            transcript.append(article);
        });
        if (!readOnly && !messages.length) {
            const empty = document.createElement('p');
            empty.className = 'text-sm text-muted';
            empty.textContent = 'Ask a question to start.';
            transcript.append(empty);
        }
    };
    const restoreWorkspace = async id => {
        const generation = ++restoreGeneration;
        messages = [];
        currentSolution = null;
        readOnly = false;
        historyPanel.hidden = true;
        currentView.hidden = false;
        transcript.hidden = false;
        question.hidden = false;
        questionLabel.hidden = false;
        composer.hidden = false;
        composerActions.hidden = false;
        submit.hidden = false;
        readOnlyNotice.hidden = true;
        contextLabel.textContent = 'Current workspace';
        renderMessages();
        showCurrentSolution();
        if (id === 'draft') {
            try {
                let raw = localStorage.getItem(storageKey);
                if (!raw) {
                    raw = localStorage.getItem(legacyStorageKeyFor('draft'));
                }
                const saved = JSON.parse(raw || '[]');
                if (Array.isArray(saved)) messages = saved;
                else if (saved && typeof saved.question === 'string') {
                    messages = saved.question ? [{role: 'user', content: saved.question, metadata: {}}] : [];
                    if (saved.solution) messages.push({role: 'assistant', content: saved.solution.explanation || 'Generated MATLAB solution', metadata: {solution: saved.solution}});
                } else messages = [];
            } catch { messages = []; }
        } else {
            setStatus('Loading conversation…');
            try {
                const data = await request(serverUrlFor(id));
                if (generation !== restoreGeneration || activeWorkspaceId !== id) return;
                messages = data.messages || [];
                if (!messages.length) {
                    try {
                        const legacy = JSON.parse(localStorage.getItem(legacyStorageKeyFor(id)) || 'null');
                        if (legacy && typeof legacy.question === 'string') {
                            const imported = legacy.question ? [{role: 'user', content: legacy.question, metadata: {}}] : [];
                            if (legacy.solution) imported.push({role: 'assistant', content: legacy.solution.explanation || 'Generated MATLAB solution', metadata: {solution: legacy.solution}});
                            for (const item of imported) {
                                const savedMessage = await queueSave(id, item);
                                if (generation !== restoreGeneration || activeWorkspaceId !== id) return;
                                if (savedMessage.message) item.id = savedMessage.message.id;
                            }
                            messages = imported;
                            localStorage.removeItem(legacyStorageKeyFor(id));
                        }
                    } catch { /* Invalid legacy cache is ignored. */ }
                }
                if (generation !== restoreGeneration || activeWorkspaceId !== id) return;
                try { localStorage.setItem(storageKey, JSON.stringify(messages)); } catch { /* Server remains authoritative. */ }
                if (!pendingSyncFailed) setStatus('');
            } catch {
                if (generation !== restoreGeneration || activeWorkspaceId !== id) return;
                try { messages = JSON.parse(localStorage.getItem(storageKey) || '[]'); } catch { messages = []; }
                setStatus('Could not load the latest conversation. Showing the browser copy.', 'error');
            }
        }
        if (id === 'draft') {
            cacheMessages();
            try { localStorage.removeItem(legacyStorageKeyFor('draft')); } catch { /* Preserve the new cache if cleanup is unavailable. */ }
        }
        const latestResponse = [...messages].reverse().find(item =>
            item.role === 'assistant' && (item.metadata?.response || item.metadata?.solution)
        );
        currentSolution = latestResponse?.metadata?.response || latestResponse?.metadata?.solution || null;
        renderMessages();
        showCurrentSolution();
    };
    const showHistory = async () => {
        transferConfirmation.hidden = true;
        transfer.hidden = false;
        historyPanel.hidden = false;
        currentView.hidden = true;
        transcript.hidden = true;
        question.hidden = true;
        questionLabel.hidden = true;
        composer.hidden = true;
        composerActions.hidden = true;
        submit.hidden = true;
        result.hidden = true;
        readOnlyNotice.hidden = true;
        historyList.replaceChildren();
        historyStatus.textContent = 'Loading conversations…';
        try {
            const data = await request(historyUrl);
            historyStatus.textContent = data.conversations.length ? '' : 'No saved assistant conversations yet.';
            data.conversations.forEach(item => {
                const li = document.createElement('li');
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'ai-assistant-history-item';
                const title = document.createElement('span');
                title.className = 'ai-assistant-history-title';
                title.textContent = item.workspace_name;
                const preview = document.createElement('span');
                preview.className = 'ai-assistant-history-preview';
                preview.textContent = item.preview;
                const meta = document.createElement('span');
                meta.className = 'ai-assistant-history-meta';
                meta.textContent = item.message_count + ' messages · ' + new Date(item.updated_at).toLocaleString();
                button.append(title, preview, meta);
                button.addEventListener('click', () => openHistorical(item));
                li.append(button);
                historyList.append(li);
            });
        } catch (error) {
            historyStatus.textContent = error.message;
        }
    };
    const openHistorical = async item => {
        transferConfirmation.hidden = true;
        transfer.hidden = false;
        historyStatus.textContent = 'Loading conversation…';
        try {
            const url = detailUrl.replace('/0/', '/' + item.id + '/');
            const data = await request(url);
            messages = data.messages || [];
            historicalWorkspaceId = String(data.workspace_id);
            readOnly = true;
            historyPanel.hidden = true;
            currentView.hidden = false;
            transcript.hidden = false;
            question.hidden = true;
            questionLabel.hidden = true;
            composer.hidden = true;
            composerActions.hidden = true;
            submit.hidden = true;
            result.hidden = true;
            readOnlyNotice.hidden = false;
            loadWorkspaceButton.disabled = false;
            loadWorkspaceButton.textContent = 'Load workspace';
            contextLabel.textContent = data.workspace_name;
            renderMessages();
        } catch (error) { historyStatus.textContent = error.message; }
    };
    const showCurrentSolution = () => {
        if (!currentSolution) { result.hidden = true; transfer.disabled = true; return; }
        result.hidden = true;
        code.textContent = currentSolution.matlab_code || 'No executable code was generated.';
        explanation.textContent = currentSolution.explanation || '';
        notes.replaceChildren();
        (currentSolution.notes || []).forEach(note => { const li = document.createElement('li'); li.textContent = note; notes.append(li); });
        result.hidden = true;
        transfer.disabled = !currentSolution.matlab_code;
    };
    const restore = () => {
        question.value = '';
        currentSolution = null;
        result.hidden = true;
        code.textContent = '';
        explanation.textContent = '';
        notes.replaceChildren();
        transfer.disabled = true;
        setStatus('');
        if (authenticated) restoreWorkspace(activeWorkspaceId);
    };
    const open = () => {
        returnFocus = document.activeElement;
        if (closeTimer) window.clearTimeout(closeTimer);
        modal.hidden = false;
        requestAnimationFrame(() => modal.classList.add('is-open'));
        document.documentElement.classList.add('overflow-hidden');
        if (authenticated) {
            historyToggle.hidden = false;
            auth.hidden = true;
            content.hidden = false;
            restore();
            question.focus({preventScroll: true});
        } else {
            historyToggle.hidden = true;
            content.hidden = true;
            auth.hidden = false;
            const link = auth.querySelector('a');
            link.href = loginUrl + '?next=' + encodeURIComponent(location.pathname + location.search);
            link.focus({preventScroll: true});
        }
    };
    const close = () => {
        transferConfirmation.hidden = true;
        transfer.hidden = false;
        modal.classList.remove('is-open');
        if (closeTimer) window.clearTimeout(closeTimer);
        closeTimer = window.setTimeout(() => { modal.hidden = true; closeTimer = null; }, 260);
        document.documentElement.classList.remove('overflow-hidden');
        if (returnFocus?.isConnected) returnFocus.focus({preventScroll: true});
    };
    const focusable = () => [...dialog.querySelectorAll('button:not([disabled]):not([hidden]), textarea:not([disabled]):not([hidden]), a[href]:not([hidden])')].filter(el => el.getClientRects().length);
    trigger.addEventListener('click', open);
    document.addEventListener('plottwist:open-ai-assistant', open);
    modal.querySelectorAll('[data-ai-assistant-close]').forEach(button => button.addEventListener('click', close));
    modal.addEventListener('click', event => { if (event.target === modal) close(); });
    document.addEventListener('keydown', event => {
        if (modal.hidden) return;
        if (event.key === 'Escape') { event.preventDefault(); close(); }
        else if (event.key === 'Tab') {
            const items = focusable();
            if (!items.length) return;
            if (event.shiftKey && document.activeElement === items[0]) { event.preventDefault(); items.at(-1).focus(); }
            else if (!event.shiftKey && document.activeElement === items.at(-1)) { event.preventDefault(); items[0].focus(); }
        }
    });
    historyToggle?.addEventListener('click', showHistory);
    loadWorkspaceButton?.addEventListener('click', () => {
        if (!historicalWorkspaceId) return;
        loadWorkspaceButton.disabled = true;
        loadWorkspaceButton.textContent = 'Loading workspace…';
        document.dispatchEvent(new CustomEvent('plottwist:load-workspace', {detail: {workspaceId: historicalWorkspaceId}}));
    });
    document.addEventListener('plottwist:workspace-load-failed', event => {
        if (String(event.detail?.workspaceId) !== historicalWorkspaceId) return;
        loadWorkspaceButton.disabled = false;
        loadWorkspaceButton.textContent = 'Retry loading workspace';
        setStatus(event.detail?.message || 'The workspace could not be loaded.', 'error');
    });
    historyBack?.addEventListener('click', () => restoreWorkspace(activeWorkspaceId));
    question.addEventListener('input', () => setStatus(''));
    submit.addEventListener('click', async () => {
        const value = question.value.trim();
        if (!value) { setStatus('Enter a message.', 'error'); question.focus(); return; }
        if (readOnly || activeWorkspaceId === 'draft' && !authenticated) return;
        submit.disabled = true;
        question.disabled = true;
        submit.setAttribute('aria-label', 'Sending message');
        submit.title = 'Sending message';
        submit.classList.add('is-loading');
        setStatus('Preparing a response…');
        const requestWorkspaceId = activeWorkspaceId;
        const userMessage = {role: 'user', content: value, metadata: {}};
        try {
            if (requestWorkspaceId === 'draft') {
                // Unsaved workspaces have no server-side conversation yet. Keep
                // their temporary transcript local and promote it on workspace save.
                await persistMessage(userMessage);
                const context = [];
                let contextSize = 0;
                for (const item of messages.slice(-6, -1)) {
                    const assistantResponse = item.role === 'assistant'
                        ? (item.metadata?.response || item.metadata?.solution) : null;
                    const contextContent = assistantResponse?.matlab_code
                        ? item.content + '\\nMATLAB code:\\n' + assistantResponse.matlab_code
                        : item.content;
                    if (contextSize + contextContent.length > 48000) continue;
                    context.push({role: item.role, content: contextContent});
                    contextSize += contextContent.length;
                }
                const data = await request(trigger.dataset.generateUrl, {
                    method: 'POST', body: JSON.stringify({question: value, history: context}),
                });
                if (activeWorkspaceId !== requestWorkspaceId) return;
                const solution = {matlab_code: data.matlab_code || '', explanation: data.explanation, notes: data.notes || []};
                const assistantMessage = {
                    role: 'assistant', content: data.explanation,
                    metadata: {response: solution, ...(solution.matlab_code ? {solution} : {})},
                };
                await persistMessage(assistantMessage);
                currentSolution = solution;
                showCurrentSolution();
                renderMessages();
                question.value = '';
                setStatus(data.matlab_code ? 'Response received. Review the MATLAB code before using it.' : 'Response received.', 'success');
            } else {
                // A saved workspace turn is one backend operation: the server
                // persists both messages and derives context from its own history.
                const data = await request(turnUrlFor(requestWorkspaceId), {
                    method: 'POST', body: JSON.stringify({question: value}),
                });
                if (activeWorkspaceId !== requestWorkspaceId) return;
                messages.push(data.user_message, data.assistant_message);
                cacheMessages();
                const solution = data.assistant_message.metadata?.response
                    || data.assistant_message.metadata?.solution || null;
                currentSolution = solution;
                renderMessages();
                showCurrentSolution();
                question.value = '';
                setStatus(solution?.matlab_code
                    ? 'Response received. Review the MATLAB code before using it.'
                    : 'Response received.', 'success');
            }
        } catch (error) {
            if (requestWorkspaceId !== 'draft' && activeWorkspaceId === requestWorkspaceId) {
                // A response may have been committed even when the connection
                // failed before the browser received it. Re-read the server copy.
                await restoreWorkspace(requestWorkspaceId);
                if (error.data?.user_message
                    && !messages.some(item => item.id === error.data.user_message.id)) {
                    messages.push(error.data.user_message);
                    renderMessages();
                    cacheMessages();
                }
            }
            setStatus(error.message || 'The request failed. The question remains available for retry.', 'error');
        } finally {
            submit.disabled = false;
            question.disabled = false;
            submit.setAttribute('aria-label', 'Send message');
            submit.title = 'Send message';
            submit.classList.remove('is-loading');
        }
    });
    const transferConfirmation = modal.querySelector('#ai-assistant-transfer-confirmation');
    const confirmTransfer = modal.querySelector('#ai-assistant-confirm-transfer');
    const cancelTransfer = modal.querySelector('#ai-assistant-cancel-transfer');
    currentView.append(transferConfirmation);
    transfer.addEventListener('click', () => {
        if (!currentSolution?.matlab_code) return;
        transferConfirmation.hidden = false; transfer.hidden = true; confirmTransfer.focus();
    });
    cancelTransfer.addEventListener('click', () => {
        transferConfirmation.hidden = true; transfer.hidden = false; transfer.focus();
    });
    confirmTransfer.addEventListener('click', () => {
        if (!currentSolution?.matlab_code) return;
        const source = currentSolution.matlab_code;
        close();
        window.dispatchEvent(new CustomEvent('plottwist:replace-matlab-source', {detail: {source}}));
        transferConfirmation.hidden = true; transfer.hidden = false;
    });
    document.addEventListener('plottwist:workspace-changed', async event => {
        if (!authenticated) return;
        const previousId = activeWorkspaceId;
        const previousMessages = [...messages];
        activeWorkspaceId = String(event.detail?.workspaceId || 'draft');
        storageKey = storageKeyFor(activeWorkspaceId);
        if (event.detail?.action === 'save' && previousId === 'draft' && activeWorkspaceId !== 'draft') {
            try { localStorage.setItem(storageKey, JSON.stringify(previousMessages)); } catch { /* Server remains the durable copy. */ }
            try {
                for (const message of previousMessages) await queueSave(activeWorkspaceId, message);
                try {
                    localStorage.removeItem(storageKeyFor('draft'));
                    localStorage.removeItem(legacyStorageKeyFor('draft'));
                } catch { /* Ignore storage failure. */ }
            } catch { setStatus('The draft conversation could not be fully synchronized.', 'error'); }
        }
        restoreWorkspace(activeWorkspaceId);
    });
    restore();
})();