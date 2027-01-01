import { EditorState, Compartment } from "@codemirror/state";
import { EditorView, keymap, lineNumbers } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { bracketMatching, HighlightStyle, StreamLanguage, indentOnInput, syntaxHighlighting } from "@codemirror/language";
import { octave } from "@codemirror/legacy-modes/mode/octave";
import { tags } from "@lezer/highlight";
import hljs from "highlight.js/lib/core";
import python from "highlight.js/lib/languages/python";
import "../css/workspace-editor.css";

hljs.registerLanguage("python", python);

(() => {
    const form = document.querySelector('#run-form');
    const engineToggle = document.querySelector('#native-transpiler-toggle');
    if (form && engineToggle) {
        const baseAction = new URL(form.action, window.location.href);
        baseAction.searchParams.delete('engine');

        const updateEngine = () => {
            const action = new URL(baseAction.href);
            if (engineToggle.checked) action.searchParams.set('engine', 'native');
            form.action = action.href;
        };

        engineToggle.addEventListener('change', updateEngine);
        updateEngine();
    }
    const source = document.querySelector('#matlab-code');
    const button = document.querySelector('#run-button');
    const label = document.querySelector('#run-label');
    const status = document.querySelector('#run-help');
    const results = document.querySelector('#results');
    const clearSource = document.querySelector('#clear-source');
    const matlabDownload = document.querySelector('#matlab-download');
    const matlabDownloadHelp = document.querySelector('#matlab-download-help');
    let running = false;
    let latestExecutionId = document.querySelector('#workspace-execution-id')?.value || '';
    let editorView = null;
    const editable = new Compartment();

    const focusSource = () => editorView ? editorView.focus() : source.focus();
    const setEditorEditable = (value) => {
        if (editorView) editorView.dispatch({effects: editable.reconfigure(EditorView.editable.of(value))});
    };

    const matlabHighlight = HighlightStyle.define([
        {tag: tags.comment, class: "cm-syntax-comment"},
        {tag: tags.keyword, class: "cm-syntax-keyword"},
        {tag: tags.string, class: "cm-syntax-string"},
        {tag: tags.number, class: "cm-syntax-number"},
        {tag: tags.operator, class: "cm-syntax-operator"},
        {tag: tags.variableName, class: "cm-syntax-variable"},
        {tag: tags.standard(tags.variableName), class: "cm-syntax-builtin"},
        {tag: tags.typeName, class: "cm-syntax-type"},
        {tag: tags.bool, class: "cm-syntax-constant"},
    ]);

    const editorHost = document.querySelector('#matlab-editor');
    if (editorHost) {
        editorView = new EditorView({
            state: EditorState.create({
                doc: source.value,
                extensions: [
                    lineNumbers(),
                    history(),
                    indentOnInput(),
                    bracketMatching(),
                    keymap.of([...defaultKeymap, ...historyKeymap]),
                    StreamLanguage.define(octave),
                    syntaxHighlighting(matlabHighlight),
                    editable.of(EditorView.editable.of(true)),
                    EditorView.contentAttributes.of({
                        "id": "matlab-editor-input",
                        "aria-label": "MATLAB source",
                        "aria-describedby": "source-help run-help",
                        "spellcheck": "false",
                        "autocapitalize": "off",
                        "autocomplete": "off",
                    }),
                    EditorView.updateListener.of((update) => {
                        if (update.docChanged) {
                            source.value = update.state.doc.toString();
                            updateCopyControls();
                        }
                    }),
                ],
            }),
            parent: editorHost,
        });
        source.hidden = true;
        source.required = false;
    }

    const highlightPython = () => {
        const code = results.querySelector('#python-code code.language-python');
        if (code && !code.dataset.highlighted) hljs.highlightElement(code);
    };

    // Native <details> state may be restored when a page is revisited.
    // Reapply the collapsed default after the browser completes page restoration.
    window.addEventListener('pageshow', () => {
        const pythonDetails = results.querySelector('#python-details');
        if (pythonDetails) pythonDetails.open = false;
    });

    const copyTimers = new WeakMap();
    const copying = new WeakSet();
    const updateCopyControls = () => {
        document.querySelectorAll('[data-copy-target]').forEach(action => {
            action.hidden = false;
            if (action.dataset.copyTarget === 'matlab') action.disabled = !source.value;
        });
    };

    window.addEventListener('plottwist:replace-matlab-source', (event) => {
        const replacement = event.detail?.source;
        if (typeof replacement !== 'string' || !editorView) return;
        editorView.dispatch({
            changes: {from: 0, to: editorView.state.doc.length, insert: replacement},
        });
        source.value = replacement;
        updateCopyControls();
        focusSource();
    });

    const fallbackCopy = (text) => {
        const active = document.activeElement;
        const start = active.selectionStart;
        const end = active.selectionEnd;
        const direction = active.selectionDirection;
        const selection = window.getSelection();
        const ranges = Array.from({length: selection.rangeCount}, (_, index) => selection.getRangeAt(index));
        const temporary = document.createElement('textarea');
        temporary.value = text;
        temporary.readOnly = true;
        temporary.style.cssText = 'position:fixed;left:-9999px;top:0;';
        // Clipboard event data preserves even CRLF in the original Python text.
        const preserveText = (event) => {
            if (!event.clipboardData) return;
            event.clipboardData.setData('text/plain', text);
            event.preventDefault();
        };
        document.body.append(temporary);
        document.addEventListener('copy', preserveText);
        try {
            temporary.select();
            if (!document.execCommand('copy')) throw new Error('Copy failed');
        } finally {
            document.removeEventListener('copy', preserveText);
            temporary.remove();
            active.focus({preventScroll: true});
            if (typeof start === 'number') active.setSelectionRange(start, end, direction);
            else {
                selection.removeAllRanges();
                ranges.forEach(range => selection.addRange(range));
            }
        }
    };

    // Delegation also handles the Python control after Django replaces results.
    document.querySelector('#workspace').addEventListener('click', async (event) => {
        const action = event.target.closest('[data-copy-target]');
        if (!action || action.disabled || copying.has(action)) return;
        event.preventDefault();
        const target = action.dataset.copyTarget;
        const feedback = document.querySelector(`#${target}-copy-status`);
        const copyLabel = action.querySelector('[data-copy-label]');
        clearTimeout(copyTimers.get(action));
        feedback.textContent = '';
        copyLabel.textContent = 'Copy';
        // Keep native focus while ignoring repeat clicks during the write.
        copying.add(action);
        action.setAttribute('aria-disabled', 'true');
        try {
            // Read at click time. JSON avoids HTML's line-ending normalization.
            const text = target === 'matlab' ? source.value
                : JSON.parse(results.querySelector('#python-source').textContent);
            if (navigator.clipboard?.writeText) {
                try {
                    await navigator.clipboard.writeText(text);
                } catch {
                    fallbackCopy(text);
                }
            } else fallbackCopy(text);
            copyLabel.textContent = 'Copied';
            feedback.textContent = target === 'matlab' ? 'MATLAB source copied.' : 'Python code copied.';
            copyTimers.set(action, setTimeout(() => {
                copyLabel.textContent = 'Copy';
                feedback.textContent = '';
            }, 2500));
        } catch {
            feedback.textContent = 'Copy failed. Select the code and copy it manually.';
        } finally {
            copying.delete(action);
            action.removeAttribute('aria-disabled');
            action.disabled = target === 'matlab' && !source.value;
        }
    });
    source.addEventListener('input', updateCopyControls);
    updateCopyControls();
    highlightPython();

    // The current checkboxes are the selection state. Delegated handlers survive
    // result replacement without registering another set of event listeners.
    const updateSelection = () => {
        const selection = results.querySelector('#figure-selection');
        if (!selection) return;
        const choices = [...selection.querySelectorAll('input[name="indices"]')];
        const count = choices.filter(choice => choice.checked).length;
        const summary = selection.querySelector('#selection-count');
        summary.hidden = false;
        summary.textContent = `${count} of ${choices.length} selected`;
        selection.querySelectorAll('[data-combined-export]').forEach(action => {
            action.disabled = count === 0;
        });
        selection.querySelectorAll('[data-selection-action]').forEach(action => {
            action.hidden = false;
            action.disabled = action.dataset.selectionAction === 'all'
                ? count === choices.length : count === 0;
        });
        selection.querySelector('#selection-help').textContent = count === 0
            ? 'Select at least one figure to enable combined exports.'
            : 'Combined exports include the checked figures in their original order.';
    };

    results.addEventListener('change', (event) => {
        if (event.target.matches('input[name="indices"]')) updateSelection();
    });
    results.addEventListener('click', (event) => {
        const action = event.target.closest('[data-selection-action]');
        if (!action) return;
        results.querySelectorAll('input[name="indices"]').forEach(choice => {
            choice.checked = action.dataset.selectionAction === 'all';
        });
        updateSelection();
    });
    results.addEventListener('submit', (event) => {
        if (event.target.id === 'figure-selection'
                && !event.target.querySelector('input[name="indices"]:checked')) {
            event.preventDefault();
            updateSelection();
            event.target.querySelector('[data-selection-action="all"]').focus();
        }
    });
    updateSelection();

    clearSource.hidden = false;
    clearSource.addEventListener('click', () => {
        if (running) return;
        if (editorView) {
            editorView.dispatch({changes: {from: 0, to: editorView.state.doc.length, insert: ''}});
        } else source.value = '';
        updateCopyControls();
        status.textContent = 'Source cleared. Enter MATLAB code to run.';
        focusSource();
    });

    // Saved workspaces are independent database snapshots; Run never saves them.
    const saveButton = document.querySelector('#workspace-save');
    const menuToggle = document.querySelector('#workspace-menu-toggle');
    const menuPanel = document.querySelector('#workspace-menu-panel');
    const menuClose = document.querySelector('#workspace-menu-close');
    const openToggle = document.querySelector('#workspace-open-toggle');
    const openPanel = document.querySelector('#workspace-open-panel');
    const openClose = document.querySelector('#workspace-open-close');
    const workspaceName = document.querySelector('#workspace-name');
    const workspaceId = document.querySelector('#workspace-id');
    const savedList = document.querySelector('#workspace-list');
    const savedStatus = document.querySelector('#workspace-list-status');
    const saveStatus = document.querySelector('#workspace-save-status');
    let currentWorkspaceName = '';
    const csrfToken = form.querySelector('[name="csrfmiddlewaretoken"]').value;

    const setMenuOpen = (open) => {
        menuPanel.hidden = !open;
        menuToggle.setAttribute('aria-expanded', String(open));
        document.documentElement.classList.toggle('overflow-hidden', open || !openPanel.hidden);
        if (open) workspaceName.focus();
    };
    const setOpenPanel = (open) => {
        openPanel.hidden = !open;
        openToggle.setAttribute('aria-expanded', String(open));
        document.documentElement.classList.toggle('overflow-hidden', open || !menuPanel.hidden);
        if (open) {
            loadSavedWorkspaces();
            openClose.focus();
        }
    };

    const requestJSON = async (url, options = {}) => {
        const response = await fetch(url, {
            credentials: 'same-origin',
            ...options,
            headers: {
                'Accept': 'application/json',
                ...(options.body ? {'Content-Type': 'application/json'} : {}),
                'X-CSRFToken': csrfToken,
                ...options.headers,
            },
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'The workspace request failed.');
        return data;
    };

    const loadSavedWorkspaces = async () => {
        if (saveButton.dataset.authenticated !== 'true') {
            savedStatus.textContent = 'Sign in to access saved workspaces.';
            savedList.replaceChildren();
            return;
        }
        savedStatus.textContent = 'Loading…';
        try {
            const data = await requestJSON(saveButton.dataset.listUrl);
            savedList.replaceChildren();
            data.workspaces.forEach(item => {
                const li = document.createElement('li');
                const open = document.createElement('button');
                const name = document.createElement('span');
                open.type = 'button';
                open.className = 'workspace-card';
                name.className = 'workspace-card-name';
                name.textContent = item.name;
                open.append(name);
                open.addEventListener('click', () => restoreWorkspace(item.id));
                li.append(open);
                savedList.append(li);
            });
            savedStatus.textContent = data.workspaces.length
                ? 'Select a workspace to restore it.'
                : 'No saved workspaces yet.';
        } catch (error) {
            savedStatus.textContent = error.message;
        }
    };

    const restoreWorkspace = async (id) => {
        try {
            const url = saveButton.dataset.detailUrl.replace(/0\/$/, String(id) + '/');
            const data = await requestJSON(url);
            if (editorView) {
                editorView.dispatch({
                    changes: {from: 0, to: editorView.state.doc.length, insert: data.matlab_code},
                });
            }
            source.value = data.matlab_code;

            const python = results.querySelector('#python-code code');
            if (python) {
                python.textContent = data.python_code || '# No generated Python was saved.';
                delete python.dataset.highlighted;
                hljs.highlightElement(python);
            }
            const pythonSource = results.querySelector('#python-source');
            if (pythonSource) pythonSource.textContent = JSON.stringify(data.python_code || '');

            const figures = results.querySelector('#figure-workspace');
            if (figures) {
                figures.replaceChildren();
                const heading = document.createElement('h2');
                heading.className = 'border-b border-rule px-4 py-3 text-base font-semibold';
                heading.textContent = 'Saved figures (' + data.figures.length + ')';
                figures.append(heading);
                data.figures.forEach(figure => {
                    const item = document.createElement('div');
                    item.className = 'border-b border-rule p-4';
                    const image = document.createElement('img');
                    image.src = figure.url;
                    image.alt = figure.name;
                    image.className = 'mx-auto block h-auto max-h-[32rem] max-w-full';
                    const download = document.createElement('a');
                    download.href = figure.url + '?download=1';
                    download.download = figure.name;
                    download.textContent = 'Download PNG';
                    download.className = 'mt-2 inline-flex min-h-10 items-center text-sm text-accent underline underline-offset-4';
                    item.append(image, download);
                    figures.append(item);
                });
            }

            workspaceId.value = String(data.id);
            document.dispatchEvent(new CustomEvent('plottwist:workspace-changed', {
                detail: {workspaceId: workspaceId.value, action: 'restore'},
            }));
            currentWorkspaceName = data.name;
            workspaceName.value = data.name;
            latestExecutionId = '';
            document.querySelector('#workspace-execution-id').value = '';
            status.textContent = 'Restored ' + data.name + '. Run the source to generate a fresh result.';
            setOpenPanel(false);
            setMenuOpen(false);
            focusSource();
            updateCopyControls();
        } catch (error) {
            savedStatus.textContent = error.message;
            document.dispatchEvent(new CustomEvent('plottwist:workspace-load-failed', {
                detail: {workspaceId: String(id), message: error.message},
            }));
        }
    };

    document.addEventListener('plottwist:load-workspace', event => {
        const id = Number(event.detail?.workspaceId);
        if (Number.isInteger(id) && id > 0) restoreWorkspace(id);
    });

    menuToggle.addEventListener('click', () => setMenuOpen(menuPanel.hidden));
    menuClose.addEventListener('click', () => {
        setMenuOpen(false);
        menuToggle.focus();
    });
    menuPanel.addEventListener('click', event => {
        if (event.target === menuPanel) {
            setMenuOpen(false);
            menuToggle.focus();
        }
    });
    openToggle.addEventListener('click', () => setOpenPanel(openPanel.hidden));
    openClose.addEventListener('click', () => {
        setOpenPanel(false);
        openToggle.focus();
    });
    openPanel.addEventListener('click', event => {
        if (event.target === openPanel) {
            setOpenPanel(false);
            openToggle.focus();
        }
    });
    openPanel.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !openPanel.hidden) {
            setOpenPanel(false);
            openToggle.focus();
            return;
        }
        if (event.key !== 'Tab' || openPanel.hidden) return;
        const focusable = [...openPanel.querySelectorAll('button:not([disabled]), input:not([disabled]), [href], [tabindex]:not([tabindex="-1"])')];
        if (!focusable.length) return;
        const first = focusable[0], last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    });
    menuPanel.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !menuPanel.hidden) {
            setMenuOpen(false);
            menuToggle.focus();
            return;
        }
        if (event.key !== 'Tab' || menuPanel.hidden) return;
        const focusable = [...menuPanel.querySelectorAll('button:not([disabled]), input:not([disabled]), [href], [tabindex]:not([tabindex="-1"])')];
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

    saveButton.addEventListener('click', async () => {
        if (saveButton.dataset.authenticated !== 'true') return;
        if (running) return;
        const name = workspaceName.value.trim();
        if (!name) {
            workspaceName.setAttribute('aria-invalid', 'true');
            workspaceName.focus();
            saveStatus.textContent = 'Enter a name for this workspace.';
            return;
        }
        workspaceName.removeAttribute('aria-invalid');
        const payload = {
            name,
            workspace_id: workspaceId.value || null,
            execution_id: latestExecutionId || null,
            matlab_code: source.value,
        };
        saveButton.disabled = true;
        saveStatus.textContent = 'Saving…';
        try {
            const data = await requestJSON(saveButton.dataset.saveUrl, {
                method: 'POST',
                body: JSON.stringify(payload),
            });
            workspaceId.value = String(data.id);
            document.dispatchEvent(new CustomEvent('plottwist:workspace-changed', {
                detail: {workspaceId: workspaceId.value, action: 'save'},
            }));
            currentWorkspaceName = data.name;
            workspaceName.value = data.name;
            saveStatus.textContent = 'Saved ' + data.name + '.';
            status.textContent = 'Workspace saved.';
        } catch (error) {
            saveStatus.textContent = error.message;
        } finally {
            saveButton.disabled = false;
        }
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (running) return;
        if (editorView) source.value = editorView.state.doc.toString();
        if (!source.value.trim()) {
            status.textContent = 'Enter MATLAB source code to run.';
            focusSource();
            return;
        }
        if (new TextEncoder().encode(source.value).length > Number(form.dataset.maxBytes)) {
            status.textContent = 'MATLAB source exceeds the 64 KiB limit.';
            return;
        }
        // JSON preserves source line endings instead of multipart normalization.
        const data = {matlab_code: source.value};
        running = true;
        button.disabled = true;
        clearSource.disabled = true;
        source.readOnly = true;
        setEditorEditable(false);
        results.setAttribute('aria-busy', 'true');
        label.textContent = 'Running…';
        status.textContent = 'Translating and running your code…';
        try {
            const response = await fetch(form.action, {
                method: 'POST', body: JSON.stringify(data), credentials: 'same-origin',
                headers: {
                    'Accept': 'application/json', 'Content-Type': 'application/json',
                    'X-CSRFToken': form.querySelector('[name="csrfmiddlewaretoken"]').value,
                },
            });
            if (!response.headers.get('Content-Type')?.includes('application/json')) {
                throw new Error(response.status === 403
                    ? 'The request was rejected. Refresh the page and try again.'
                    : 'The request could not complete. Try again.');
            }
            const result = await response.json();
            if (typeof result.html !== 'string') throw new Error('The response could not be read. Try again.');
            // HTML is rendered by Django with autoescaping; provider text is never inserted directly.
            results.innerHTML = result.html;
            // Results are injected after the initial pageshow event, so enforce the disclosure default here too.
            const pythonDetails = results.querySelector('#python-details');
            if (pythonDetails) pythonDetails.open = false;
            latestExecutionId = result.execution_id || '';
            document.querySelector('#workspace-execution-id').value = latestExecutionId;
            highlightPython();
            updateCopyControls();
            updateSelection();
            matlabDownload.hidden = !result.matlab_download_url;
            matlabDownloadHelp.hidden = !result.matlab_download_url;
            if (result.matlab_download_url) matlabDownload.href = result.matlab_download_url;
            else matlabDownload.removeAttribute('href');
            status.innerHTML = result.success ? 'Run completed. Results are available below.'+ '<a class="text-[#31543f] font-medium" href="#figure-workspace">View results ↓</a>' : 'Run could not complete. See the '+'<a href="#command-panel" class=" font-medium text-[#31543f]">Command window</a> below.';
        } catch (error) {
            status.textContent = error instanceof TypeError
                ? 'Connection failed. Your source has been kept. Try again.'
                : error instanceof SyntaxError ? 'The response could not be read. Try again.' : error.message;
        } finally {
            running = false;
            button.disabled = false;
            clearSource.disabled = false;
            source.readOnly = false;
            setEditorEditable(true);
            results.removeAttribute('aria-busy');
            label.textContent = 'Run';
        }
    });
})();
