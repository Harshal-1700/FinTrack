(() => {
    document.querySelectorAll("[data-copy-target]").forEach((button) => {
        button.addEventListener("click", async () => {
            const target = document.getElementById(button.dataset.copyTarget);
            if (!target) {
                return;
            }
            const value = target.textContent.trim();
            try {
                await navigator.clipboard.writeText(value);
                button.textContent = button.dataset.copySuccess || "Copied";
                window.setTimeout(() => {
                    button.textContent = "Copy FinTrack ID";
                }, 2000);
            } catch {
                const selected = window.getSelection();
                const range = document.createRange();
                range.selectNodeContents(target);
                selected.removeAllRanges();
                selected.addRange(range);
                button.textContent = "Select and copy";
            }
        });
    });

    document.querySelectorAll('input[type="password"]').forEach((input, index) => {
        const wrapper = document.createElement("div");
        wrapper.className = "password-input-wrap";
        input.parentNode.insertBefore(wrapper, input);
        wrapper.appendChild(input);

        if (!input.id) {
            input.id = `password-field-${index + 1}`;
        }

        const button = document.createElement("button");
        button.className = "password-toggle";
        button.type = "button";
        button.setAttribute("aria-label", "Show password");
        button.setAttribute("aria-controls", input.id);
        button.setAttribute("aria-pressed", "false");
        button.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"></path><circle cx="12" cy="12" r="3"></circle></svg><span class="visually-hidden">Show password</span>';
        button.addEventListener("click", () => {
            const showPassword = input.type === "password";
            input.type = showPassword ? "text" : "password";
            button.setAttribute("aria-label", showPassword ? "Hide password" : "Show password");
            button.setAttribute("aria-pressed", String(showPassword));
            button.querySelector(".visually-hidden").textContent =
                showPassword ? "Hide password" : "Show password";
        });
        wrapper.appendChild(button);
    });

    const shell = document.querySelector(".app-shell");
    const toggle = document.querySelector("[data-sidebar-toggle]");
    const closeButtons = document.querySelectorAll("[data-sidebar-close]");

    if (!shell || !toggle || closeButtons.length === 0) {
        return;
    }

    const setOpen = (isOpen) => {
        shell.classList.toggle("sidebar-open", isOpen);
        toggle.setAttribute("aria-expanded", String(isOpen));
        toggle.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
    };

    const updateCategoryOptions = (transactionForm, transactionType) => {
        const categorySelect = transactionForm.querySelector("#category_id");
        const categoryTypes = JSON.parse(categorySelect.dataset.categoryTypes);
        let firstAvailable = "";
        let selectionIsAvailable = false;

        for (const option of categorySelect.options) {
            if (!option.value) {
                continue;
            }
            const isAvailable = categoryTypes[option.value] === transactionType;
            option.hidden = !isAvailable;
            option.disabled = !isAvailable;
            if (isAvailable && !firstAvailable) {
                firstAvailable = option.value;
            }
            if (isAvailable && option.selected) {
                selectionIsAvailable = true;
            }
        }

        if (!selectionIsAvailable) {
            categorySelect.value = firstAvailable;
        }
    };

    toggle.addEventListener("click", () => {
        setOpen(!shell.classList.contains("sidebar-open"));
    });
    closeButtons.forEach((button) => {
        button.addEventListener("click", () => setOpen(false));
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            setOpen(false);
        }
    });

    document.addEventListener("change", (event) => {
        if (event.target.matches("#transaction-type")) {
            const transactionForm = event.target.closest("[data-transaction-form]");
            updateCategoryOptions(transactionForm, event.target.value);
        }
    });

    document.querySelectorAll("[data-transaction-form]").forEach((form) => {
        updateCategoryOptions(
            form,
            form.querySelector("#transaction-type").value,
        );
    });

    document.addEventListener("submit", (event) => {
        const message = event.target.dataset.confirmMessage;
        if (message && !window.confirm(message)) {
            event.preventDefault();
        }
    });
})();
