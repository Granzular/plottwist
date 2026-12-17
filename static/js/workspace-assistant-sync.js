(() => {
    const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
    if (!descriptor?.get || !descriptor?.set) return;

    Object.defineProperty(HTMLInputElement.prototype, 'value', {
        ...descriptor,
        set(value) {
            const previous = descriptor.get.call(this);
            descriptor.set.call(this, value);
            const current = descriptor.get.call(this);
            if (this.id === 'workspace-id' && previous !== current) {
                document.dispatchEvent(new CustomEvent('plottwist:workspace-changed', {
                    detail: {workspaceId: current},
                }));
            }
        },
    });
})();
