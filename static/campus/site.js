const bookingForm = document.querySelector('#booking-form');
const availability = document.querySelector('#availability');

if (bookingForm && availability) {
    const dateField = bookingForm.elements.date;
    const startField = bookingForm.elements.starts_at;
    const endField = bookingForm.elements.ends_at;
    const notice = document.querySelector('#availability-message');
    let update;

    availability.addEventListener('click', (event) => {
        const slot = event.target.closest('a[data-start]');
        if (!slot || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        startField.value = slot.dataset.start;
        endField.value = slot.dataset.end;
        startField.focus();
    });

    dateField.addEventListener('change', async () => {
        update?.abort();
        availability.removeAttribute('aria-busy');
        notice.hidden = true;
        if (!dateField.value || !dateField.validity.valid) {
            availability.hidden = true;
            return;
        }

        const current = new AbortController();
        update = current;
        const url = new URL(availability.dataset.url, window.location.origin);
        url.searchParams.set('date', dateField.value);
        availability.hidden = true;
        availability.setAttribute('aria-busy', 'true');
        try {
            const response = await fetch(url, { signal: current.signal, cache: 'no-store' });
            if (!response.ok) throw new Error('Availability request failed');
            const markup = await response.text();
            if (current.signal.aborted) return;
            availability.innerHTML = markup;
            availability.hidden = false;
        } catch (error) {
            if (error.name === 'AbortError') return;
            notice.textContent = 'Расписание не загрузилось. Вы можете ввести время вручную, доступность проверится при бронировании.';
            notice.hidden = false;
        } finally {
            if (update === current) availability.removeAttribute('aria-busy');
        }
    });
}

const cancelDialog = document.querySelector('#cancel-dialog');
if (cancelDialog && typeof cancelDialog.showModal === 'function') {
    const description = document.querySelector('#cancel-description');
    let pendingForm;

    document.addEventListener('submit', (event) => {
        if (!event.target.matches('form[data-cancel]')) return;
        event.preventDefault();
        pendingForm = event.target;
        description.textContent = pendingForm.dataset.cancel;
        cancelDialog.returnValue = '';
        cancelDialog.showModal();
    });

    cancelDialog.addEventListener('close', () => {
        if (cancelDialog.returnValue === 'cancel') pendingForm?.submit();
        pendingForm = undefined;
    });
}
