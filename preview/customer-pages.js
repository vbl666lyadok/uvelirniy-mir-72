/* Client helpers for certificate selection and an indicative Trade-in quote. */
(function () {
  'use strict';
  var rub = function (n) { return new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 }).format(n) + ' ₽'; };
  var form = document.getElementById('certificate-form');
  if (form) {
    var amount = 10000;
    var custom = document.getElementById('certificate-custom');
    var contact = document.getElementById('certificate-contact');
    var error = document.getElementById('certificate-error');
    function updateCertificate() {
      var selected = form.querySelector('[name="certificate-amount"]:checked');
      var isCustom = selected.value === 'custom';
      document.getElementById('certificate-custom-wrap').hidden = !isCustom;
      custom.disabled = !isCustom;
      custom.required = isCustom;
      amount = isCustom ? Number(custom.value) : Number(selected.value);
      var valid = Number.isSafeInteger(amount) && amount >= 5000;
      error.textContent = !valid && custom.value ? 'Укажите целую сумму от 5 000 ₽.' : '';
      custom.setAttribute('aria-invalid', valid || !isCustom ? 'false' : 'true');
      document.getElementById('certificate-total').textContent = valid ? rub(amount) : 'От 5 000 ₽';
      contact.hidden = true;
      return valid;
    }
    form.addEventListener('change', updateCertificate);
    custom.addEventListener('input', updateCertificate);
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      if (!updateCertificate()) { error.textContent = 'Укажите целую сумму от 5 000 ₽.'; custom.focus(); return; }
      var text = 'Здравствуйте! Хочу выбрать подарочный сертификат «Ювелирный мир» на ' + rub(amount) + '. Подскажите способы оплаты и получения.';
      document.getElementById('certificate-summary').textContent = 'Вы выбрали сертификат на ' + rub(amount) + '. Напишите или позвоните консультанту, чтобы согласовать получение.';
      document.getElementById('certificate-email').href = 'mailto:anna.umir@mail.ru?subject=' + encodeURIComponent('Подарочный сертификат на ' + rub(amount)) + '&body=' + encodeURIComponent(text);
      contact.hidden = false;
      contact.scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
    });
    updateCertificate();
    document.querySelectorAll('[data-certificate-photo]').forEach(function (button) {
      button.addEventListener('click', function () {
        document.getElementById('certificate-photo').src = '/assets/editorial/gift-card-0' + button.dataset.certificatePhoto + '.jpg';
        document.querySelectorAll('[data-certificate-photo]').forEach(function (b) { b.setAttribute('aria-pressed', String(b === button)); });
      });
    });
  }
  var tradeForm = document.getElementById('trade-form');
  if (tradeForm) {
    var results = document.getElementById('trade-results');
    function number(id) { return Number(document.getElementById(id).value.trim().replace(/\s/g, '').replace(',', '.')); }
    function updateTrade() {
      var weight = number('trade-weight');
      var price = number('trade-price');
      var rate = Number(document.getElementById('trade-purity').value);
      var valid = Number.isFinite(weight) && weight > 0 && Number.isFinite(price) && price > 0 && weight <= 100000 && price <= 1000000000;
      document.getElementById('trade-weight').setAttribute('aria-invalid', String(!(weight > 0 && Number.isFinite(weight) && weight <= 100000)));
      document.getElementById('trade-price').setAttribute('aria-invalid', String(!(price > 0 && Number.isFinite(price) && price <= 1000000000)));
      document.getElementById('trade-error').textContent = valid ? '' : 'Укажите положительный вес и стоимость украшения.';
      results.hidden = !valid;
      if (!valid) return;
      var value = Math.round(weight * rate);
      var credit = Math.min(value, Math.floor(price * .7));
      document.getElementById('trade-value').textContent = rub(value);
      document.getElementById('trade-credit').textContent = rub(credit);
      document.getElementById('trade-pay').textContent = rub(Math.ceil(price - credit));
    }
    tradeForm.addEventListener('submit', function (event) { event.preventDefault(); updateTrade(); });
    tradeForm.addEventListener('input', updateTrade);
    tradeForm.addEventListener('change', updateTrade);
    updateTrade();
  }
})();
