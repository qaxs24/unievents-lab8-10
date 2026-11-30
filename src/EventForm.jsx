import React, { useState } from 'react';
import { ArrowRight } from 'lucide-react';

function localInput(date) {
  if (!date) return '';
  const value = new Date(date);
  return new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function EventForm({ event, lookups, onSave }) {
  const [values, setValues] = useState({
    title: event?.title ?? '',
    category: event?.category ?? lookups.categories[0] ?? '',
    date: localInput(event?.date),
    endsAt: localInput(event?.endsAt),
    venueId: event?.venueId ?? lookups.venues[0]?.id ?? '',
    capacity: event?.capacity ?? 30,
    description: event?.description ?? '',
    status: event?.status ?? 'PUBLISHED',
  });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const venue = lookups.venues.find(item => item.id === Number(values.venueId));

  function change({ target }) {
    setValues(previous => ({ ...previous, [target.name]: target.value }));
    setErrors(previous => ({ ...previous, [target.name]: '' }));
  }

  async function submit(eventObject) {
    eventObject.preventDefault();
    const errors = {};
    if (values.title.trim().length < 5) errors.title = 'Введіть щонайменше 5 символів.';
    if (!venue) errors.venueId = 'Оберіть місце проведення.';
    if (!values.description.trim()) errors.description = 'Додайте опис події.';
    if (!values.date || (!event && Date.parse(values.date) <= Date.now())) errors.date = 'Оберіть дату й час у майбутньому.';
    if (!values.endsAt || Date.parse(values.endsAt) <= Date.parse(values.date)) errors.endsAt = 'Оберіть час після початку події.';
    if (!Number.isInteger(Number(values.capacity)) || Number(values.capacity) < Math.max(1, event?.participants ?? 0)) {
      errors.capacity = 'Кількість місць має бути цілим числом і покривати підтверджену участь.';
    } else if (venue && Number(values.capacity) > venue.capacity) {
      errors.capacity = 'Максимальна місткість цього приміщення ' + venue.capacity + '.';
    }
    setErrors(errors);
    setMessage('');
    if (Object.keys(errors).length) {
      document.getElementById(Object.keys(errors)[0])?.focus();
      return;
    }
    setBusy(true);
    try {
      await onSave({
        ...values, capacity: Number(values.capacity), venueId: Number(values.venueId),
        date: event && values.date === localInput(event.date) ? event.date : new Date(values.date).toISOString(),
        endsAt: event && values.endsAt === localInput(event.endsAt) ? event.endsAt : new Date(values.endsAt).toISOString(),
      });
    } catch (failure) {
      setMessage(failure.message);
      if (failure.details) setErrors(failure.details);
    } finally {
      setBusy(false);
    }
  }

  const detail = name => errors[name] && <small className="field-error" id={name + '-error'}>{errors[name]}</small>;
  const field = (name, label, type = 'text', extra = {}) => <label>{label}
    <input id={name} name={name} type={type} value={values[name]} onChange={change} {...extra}
      aria-invalid={Boolean(errors[name])} aria-describedby={errors[name] ? name + '-error' : undefined}/>
    {detail(name)}
  </label>;

  return <form noValidate onSubmit={submit} className="event-form">
    {message && <p className="field-error" role="alert">{message}</p>}
    {field('title', 'Назва події', 'text', { maxLength: 180 })}
    <div className="form-row">
      {field('date', 'Початок', 'datetime-local')}
      {field('endsAt', 'Завершення', 'datetime-local')}
    </div>
    <div className="form-row">
      <label>Категорія<select name="category" value={values.category} onChange={change}>
        {lookups.categories.map(name => <option key={name}>{name}</option>)}
      </select>{detail('category')}</label>
      <label>Місце проведення<select id="venueId" name="venueId" value={values.venueId} onChange={change}>
        {lookups.venues.map(item => <option key={item.id} value={item.id}>{item.label} ({item.capacity} місць)</option>)}
      </select>{detail('venueId')}</label>
    </div>
    <div className="form-row">
      {field('capacity', 'Кількість місць', 'number', { min: 1, max: venue?.capacity })}
      <label>Статус<select name="status" value={values.status} onChange={change}>
        <option value="PUBLISHED">Опубліковано</option>
        <option value="DRAFT">Чернетка</option>
        <option value="CANCELLED">Скасовано</option>
        <option value="COMPLETED">Завершено</option>
      </select>{detail('status')}</label>
    </div>
    <label>Опис<textarea id="description" name="description" rows="5" maxLength="5000"
      value={values.description} onChange={change} aria-invalid={Boolean(errors.description)}/>{detail('description')}</label>
    <div className="form-actions">
      <a className="secondary" href="#/manage">Скасувати</a>
      <button className="primary" disabled={busy}>{busy ? 'Збереження…' : 'Зберегти подію'}<ArrowRight size={18}/></button>
    </div>
  </form>;
}
