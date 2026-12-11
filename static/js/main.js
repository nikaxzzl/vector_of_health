// ---------- Запись по готовому слоту врача ----------
function openSlotBooking(btn) {
    const modal = document.getElementById('bookingModal');
    const docSelect = document.getElementById('selectDoctor');
    const slotInput = document.getElementById('inputSlotId');
    const customBlock = document.getElementById('customDateTimeBlock');
    const dateInput = document.getElementById('inputDate');
    const timeInput = document.getElementById('inputTime');

    // Получаем данные из data-атрибутов кнопки
    const doctorId = btn.getAttribute('data-doctor-id');
    const doctorName = btn.getAttribute('data-doctor-name');
    const spec = btn.getAttribute('data-specialty');
    const slotId = btn.getAttribute('data-slot-id');
    const slotInfo = btn.getAttribute('data-slot-info');

    document.getElementById('modal-doc-info').innerText = `${doctorName} (${spec}) · ${slotInfo}`;
    if (docSelect) docSelect.value = String(doctorId);
    if (slotInput) slotInput.value = slotId;

    // Слот уже выбран — ручной ввод даты/времени скрыт
    if (customBlock) customBlock.style.display = 'none';
    if (dateInput) { dateInput.required = false; dateInput.value = ''; }
    if (timeInput) { timeInput.required = false; timeInput.value = ''; }

    if (modal) modal.style.display = 'flex';
}

// ---------- Свободная запись ----------
function openCustomBooking(doctorId = null) {
    const modal = document.getElementById('bookingModal');
    const docSelect = document.getElementById('selectDoctor');
    const slotInput = document.getElementById('inputSlotId');
    const customBlock = document.getElementById('customDateTimeBlock');
    const dateInput = document.getElementById('inputDate');
    const timeInput = document.getElementById('inputTime');

    document.getElementById('modal-doc-info').innerText = 'Выберите специалиста, удобную дату и время';
    if (slotInput) slotInput.value = '';
    if (doctorId !== null && docSelect) {
        docSelect.value = String(doctorId);
    }

    if (customBlock) customBlock.style.display = 'flex';
    if (dateInput) {
        dateInput.required = true;
        dateInput.min = new Date().toISOString().split('T')[0];
    }
    if (timeInput) timeInput.required = true;

    updateTimeMax();
    if (modal) modal.style.display = 'flex';
}

function closeBooking() {
    const modal = document.getElementById('bookingModal');
    if (modal) modal.style.display = 'none';
}

// ---------- Тип оплаты ↔ полис ----------
function togglePolicyField() {
    const pay = document.getElementById('selectPayment').value;
    const polType = document.getElementById('selectPolicyType');
    const polInput = document.getElementById('inputPolicyNumber');
    if (pay === 'По полису ОМС') {
        polType.value = 'ОМС';
        polInput.required = true;
    } else if (pay === 'По полису ДМС') {
        polType.value = 'ДМС';
        polInput.required = true;
    } else {
        polType.value = '';
        polInput.required = false;
    }
}

// ---------- max для времени с учётом длительности услуги ----------
function updateTimeMax() {
    const srvSel = document.getElementById('selectService');
    const timeInp = document.getElementById('inputTime');
    if (!srvSel || !timeInp) return;

    const opt = srvSel.options[srvSel.selectedIndex];
    const m = opt && opt.text.match(/(\d+)\s*мин/);
    const dur = m ? parseInt(m[1], 10) : 30;

    // 22:00 минус длительность приёма
    const end = new Date(2000, 0, 1, 22, 0, 0);
    end.setMinutes(end.getMinutes() - dur);
    const hh = String(end.getHours()).padStart(2, '0');
    const mm = String(end.getMinutes()).padStart(2, '0');
    timeInp.max = `${hh}:${mm}`;
}

document.addEventListener('DOMContentLoaded', function () {
    const today = new Date().toISOString().split('T')[0];
    const dateInput = document.getElementById('inputDate');
    if (dateInput) dateInput.min = today;

    const srvSel = document.getElementById('selectService');
    if (srvSel) srvSel.addEventListener('change', updateTimeMax);
});

// ---------- Закрытие модалки ----------
window.addEventListener('click', function (event) {
    const modal = document.getElementById('bookingModal');
    if (event.target === modal) closeBooking();
});

document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') closeBooking();
});