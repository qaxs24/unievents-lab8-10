import React, { useState } from 'react';
import { request } from './api';

const forms = {
  login: { title: 'Вхід до UniEvents', action: 'Увійти', endpoint: 'login' },
  signup: { title: 'Створити акаунт', action: 'Зареєструватися', endpoint: 'register' },
  recovery: { title: 'Відновлення доступу', action: 'Надіслати посилання', endpoint: 'reset-link' },
  activation: { title: 'Нове посилання активації', action: 'Надіслати посилання', endpoint: 'activation-link' },
  activate: { title: 'Підтвердження адреси', action: 'Підтвердити адресу' },
  reset: { title: 'Оновлення пароля', action: 'Зберегти пароль' },
};

export function Account({ page, id, token, onLogin }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const form = forms[page];

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const data = Object.fromEntries(new FormData(event.currentTarget));
      if (token) data.token = token;
      const result = await request('/auth/' + (form.endpoint ?? page + '/' + id), {
        method: 'POST', body: JSON.stringify(data),
      });
      if (page === 'login') {
        await onLogin();
      } else {
        setSuccess(result.message);
      }
    } catch (failure) {
      const details = Object.values(failure.details ?? {}).flat();
      setError([failure.message, ...details].join(' '));
    } finally {
      setBusy(false);
    }
  }

  return <section className="form-page account-page">
    <h1>{form.title}</h1>
    {success ? <div className="empty" role="status"><p>{success}</p><a className="secondary" href="#/login">До входу</a></div> :
      <form className="event-form" onSubmit={submit}>
        {error && <p className="field-error" role="alert">{error}</p>}
        {page === 'signup' && <label>Ім’я<input name="name" autoComplete="name" required maxLength={120}/></label>}
        {!['activate', 'reset'].includes(page) && <label>Електронна адреса<input name="email" type="email" autoComplete="email" required maxLength={255}/></label>}
        {['login', 'signup', 'reset'].includes(page) && <label>{page === 'reset' ? 'Новий пароль' : 'Пароль'}
          <input type="password" name="password" autoComplete={page === 'login' ? 'current-password' : 'new-password'}
            required minLength={page === 'login' ? undefined : 12} maxLength={128}/>
        </label>}
        {['signup', 'reset'].includes(page) && <p className="muted">Від 12 символів, великі й малі літери, цифра та спеціальний символ.</p>}
        <button className="primary" disabled={busy}>{busy ? 'Зачекайте…' : form.action}</button>
        <div className="account-links">
          {page === 'login' ? <><a href="#/signup">Створити акаунт</a><a href="#/recovery">Забули пароль?</a>
            <a href="#/activation">Надіслати активацію ще раз</a></> : <a href="#/login">До входу</a>}
        </div>
      </form>}
  </section>;
}

export function CheckIn({ eventId }) {
  const [feedback, setFeedback] = useState(null);
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setFeedback(null);
    try {
      const qrToken = new FormData(event.currentTarget).get('qrToken').trim();
      await request('/events/' + eventId + '/check-in', { method: 'POST', body: JSON.stringify({ qrToken }) });
      setFeedback({ text: 'Вхід підтверджено.', success: true });
    } catch (error) {
      setFeedback({ text: error.message, success: false });
    } finally {
      setBusy(false);
    }
  }
  return <form className="event-form check-in" onSubmit={submit}>
    <h2>Перевірка квитка</h2>
    <label>Код зі сканера або квитка<input name="qrToken" required maxLength={96}/></label>
    <button className="primary" disabled={busy}>Відмітити вхід</button>
    {feedback && <p className={feedback.success ? 'success' : 'field-error'} role="status">{feedback.text}</p>}
  </form>;
}

export function TicketDetails({ id, checkedInAt }) {
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  return <div className="ticket-view">
    <p className="muted">{checkedInAt ? 'Вхід відмічено' : 'Покажіть QR-квиток на вході'}</p>
    <img width="132" height="132" src={'/api/v1/tickets/' + id + '/qr.svg'} alt="QR-квиток"/>
    <button className="secondary" onClick={async () => {
      try {
        const ticket = await request('/tickets/' + id);
        setCode(ticket.qrToken);
      } catch (failure) {
        setError(failure.message);
      }
    }}>Показати текстовий код</button>
    {code && <code>{code}</code>}
    {error && <p className="field-error" role="alert">{error}</p>}
  </div>;
}
