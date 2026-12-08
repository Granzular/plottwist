(() => {
    const eyeIcon = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
    const eyeOffIcon = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8"/><path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a15.8 15.8 0 0 1-3 3.8M6.2 6.2C3.5 8 2 12 2 12s3.6 7 10 7a10.7 10.7 0 0 0 4-.8"/></svg>';

    document.querySelectorAll('.account-form').forEach((form) => {
        const passwordInputs = form.querySelectorAll('input[type="password"]');

        passwordInputs.forEach((input) => {
            const wrapper = document.createElement('div');
            wrapper.className = 'account-password-control';
            input.parentNode.insertBefore(wrapper, input);
            wrapper.appendChild(input);

            const toggle = document.createElement('button');
            toggle.type = 'button';
            toggle.className = 'account-password-toggle';
            toggle.setAttribute('aria-label', 'Show password');
            toggle.setAttribute('aria-pressed', 'false');
            toggle.innerHTML = eyeIcon;
            wrapper.appendChild(toggle);

            toggle.addEventListener('click', () => {
                const visible = input.type === 'password';
                input.type = visible ? 'text' : 'password';
                toggle.setAttribute('aria-label', visible ? 'Hide password' : 'Show password');
                toggle.setAttribute('aria-pressed', String(visible));
                toggle.innerHTML = visible ? eyeOffIcon : eyeIcon;
                input.focus();
            });
        });

        const password = form.querySelector('[name="password1"]');
        const confirmation = form.querySelector('[name="password2"]');

        if (password && confirmation) {
            const validateMatch = () => {
                const mismatch = confirmation.value !== '' && password.value !== confirmation.value;
                confirmation.setCustomValidity(mismatch ? 'The passwords do not match.' : '');
                if (confirmation.value) {
                    confirmation.setAttribute('aria-invalid', String(mismatch));
                } else {
                    confirmation.removeAttribute('aria-invalid');
                }
            };

            password.addEventListener('input', validateMatch);
            confirmation.addEventListener('input', validateMatch);
            validateMatch();
        }

        const submit = form.querySelector('button[type="submit"]');
        if (!submit) return;

        const originalLabel = submit.textContent.trim();
        form.addEventListener('submit', () => {
            // Native constraint validation runs before this event. Let the browser
            // perform the normal Django form submission after updating the UI.
            submit.disabled = true;
            submit.setAttribute('aria-busy', 'true');
            form.setAttribute('aria-busy', 'true');
            submit.textContent = 'Submitting…';
        });

        // Restore the label if the browser restores this page from its back-forward cache.
        window.addEventListener('pageshow', () => {
            submit.disabled = false;
            submit.removeAttribute('aria-busy');
            form.removeAttribute('aria-busy');
            submit.textContent = originalLabel;
        });
    });
})();
