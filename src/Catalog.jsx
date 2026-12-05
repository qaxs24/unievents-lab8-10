import React, { useEffect, useState } from 'react';
import { ArrowUpRight, Calendar, CalendarDays, Check, Code, MapPin, Orbit, Sparkles, Users, Search } from 'lucide-react';
import { request } from './api';

export const dateLabel = (date, timeZone) => new Date(date).toLocaleDateString('uk-UA', { day: 'numeric', month: 'long', timeZone });
export const timeLabel = (date, timeZone) => new Date(date).toLocaleTimeString('uk-UA', { hour: '2-digit', minute: '2-digit', timeZone });

export function Artwork({ event }) {
  const Icon = event.tone === 'peach' ? Code : event.tone === 'lavender' ? Sparkles : event.tone === 'sand' ? Users : Orbit;
  return <div className={'art ' + event.tone}>
    <span className="art-word">{event.tag}</span><Icon size={85} strokeWidth={1}/>
    <span className="art-caption">UNIVERSITY / COMMUNITY / YOU</span>
  </div>;
}

function EventCard({ event, registration, timeZone }) {
  const href = '#/event/' + event.id;
  return <article className="event-card">
    <a href={href} aria-label={'Деталі: ' + event.title}><Artwork event={event}/></a>
    <div className="card-content">
      <div className="eyebrow"><span>{event.category}</span>
        {registration && <span className="registered"><Check size={13}/>{registration.status === 'PENDING' ? 'Очікування' : 'Ви йдете'}</span>}
      </div>
      <h3><a href={href}>{event.title}</a></h3>
      <p className="meta"><CalendarDays size={15}/>{dateLabel(event.date, timeZone)} · {timeLabel(event.date, timeZone)}</p>
      <p className="meta"><MapPin size={15}/>{event.location}</p>
      <div className="card-bottom"><span>{event.capacity - event.participants} вільних місць</span>
        <a href={href} aria-label={'Відкрити ' + event.title}><ArrowUpRight size={22}/></a></div>
    </div>
  </article>;
}

export function Catalog({ mine, events, registrations, categories }) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [date, setDate] = useState('');
  const [dateResult, setDateResult] = useState(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!date) return;
    const controller = new AbortController();
    const params = new URLSearchParams({ date });
    request('/events?' + params, { signal: controller.signal })
      .then(records => { if (!controller.signal.aborted) setDateResult({ records }); })
      .catch(error => {
        if (!controller.signal.aborted) setDateResult({ error: error.message });
      });
    return () => controller.abort();
  }, [date, retry]);

  function changeDate(value) {
    setDateResult(null);
    setDate(value);
  }

  const dateLoading = Boolean(date && !dateResult);
  const dateError = date && dateResult?.error;
  const source = date ? dateResult?.records ?? [] : events;
  const search = query.trim().toLocaleLowerCase('uk-UA');
  const visible = source
    .filter(event => (!category || event.category === category) &&
      (event.title + ' ' + event.location).toLocaleLowerCase('uk-UA').includes(search))
    .sort((first, second) => Date.parse(first.date) - Date.parse(second.date));
  const myRegistrations = new Map(registrations.map(item => [item.eventId, item]));
  return <>
    {!mine && <section className="hero">
      <div><p className="section-kicker"><span/>КАМПУС ЖИВЕ ТУТ</p>
        <h1>За межами пар.<br/><em>Ближче до свого.</em></h1>
        <p className="hero-copy">Лекції, знайомства та ідеї, що стають проєктами. Обирай подію і створюй свою університетську історію.</p>
        <a className="primary" href="#catalog" onClick={event => {
          event.preventDefault();
          document.getElementById('catalog').scrollIntoView({ behavior: 'smooth' });
        }}>Знайти свою подію<ArrowUpRight size={18}/></a>
      </div>
      <div className="hero-art" aria-hidden="true">
        <div className="orbit-ring ring1"/><div className="orbit-ring ring2"/>
        <span className="floating float1"><Code/>навчайся</span><span className="floating float2"><Users/>знайомся</span>
        <div className="hero-center"><Orbit size={110} strokeWidth={1}/><b>ТУТ<br/>ТВОЄ КОЛО</b></div>
        <span className="floating float3"><Sparkles/>створюй</span>
      </div>
    </section>}
    <section id="catalog" className="catalog">
      <div className="section-top"><div>{mine ? <h1>Мої події</h1> : <h2>Найближчі події<span>{visible.length}</span></h2>}</div>
        <div className="catalog-controls">
          {!mine && <div className="date-filter">
            <label>Дата події <input type="date" value={date} onChange={event => changeDate(event.target.value)}/></label>
            {date && <button type="button" onClick={() => changeDate('')}>Очистити дату</button>}
          </div>}
          <label className="search"><Search size={18}/><input aria-label="Пошук подій" placeholder="Назва події або місце"
            value={query} onChange={event => setQuery(event.target.value)}/></label>
        </div>
      </div>
      <div className="filters" aria-label="Категорії подій">{['', ...categories].map(name =>
        <button key={name} className={category === name ? 'selected' : ''} aria-pressed={category === name}
          onClick={() => setCategory(name)}>{name || 'Усі події'}</button>)}</div>
      {dateLoading ? <p className="empty" role="status">Завантажуємо події…</p> : dateError ?
        <div className="error-banner" role="alert">{dateError}
          <button onClick={() => { setDateResult(null); setRetry(attempt => attempt + 1); }}>Повторити</button>
        </div> : visible.length ?
        <div className="cards">{visible.map(event => <EventCard key={event.id} event={event}
          registration={myRegistrations.get(event.id)} timeZone={mine ? undefined : 'Europe/Kyiv'}/>)}</div> :
        <div className="empty"><Calendar size={35}/><h3>Поки що немає подій</h3>
          {query || category || date ? <button className="secondary"
            onClick={() => { setQuery(''); setCategory(''); changeDate(''); }}>Скинути фільтри</button> :
            mine && <a className="secondary" href="#/events">До каталогу</a>}
        </div>}
    </section>
  </>;
}
