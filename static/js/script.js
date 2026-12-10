// Запись по готовому слоту врача
function openSlotBooking(doctorId, doctorName, spec, slotId, slotInfo) {
    document.getElementById('modal-doc-info').innerText = `${doctorName} (${spec}) · ${slotInfo}`;
    document.getElementById('selectDoctor').value = doctorId;
    document.getElementById('inputSlotId').value = slotId;
    
    // Скрываем ручной выбор даты/времени, так как слот уже выбран
    document.getElementById('customDateTimeBlock').style.display = 'none';
    document.getElementById('inputDate').required = false;
    document.getElementById('inputTime').required = false;
    
    document.getElementById('bookingModal').style.display = 'flex';
}

// Свободная запись через кнопку "Записаться на приём" или "Выбрать дату и время"
function openCustomBooking(doctorId = null) {
    document.getElementById('modal-doc-info').innerText = 'Выберите специалиста, удобную дату и время';
    document.getElementById('inputSlotId').value = '';
    if (doctorId) {
        document.getElementById('selectDoctor').value = doctorId;
    }
    
    // Показываем ручной выбор даты и времени
    document.getElementById('customDateTimeBlock').style.display = 'flex';
    document.getElementById('inputDate').required = true;
    document.getElementById('inputTime').required = true;
    
    document.getElementById('bookingModal').style.display = 'flex';
}

function closeBooking() {
    document.getElementById('bookingModal').style.display = 'none';
}
