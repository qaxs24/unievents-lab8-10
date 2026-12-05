import React, { useEffect, useState } from 'react';
import { ArrowLeft, ArrowUpRight, CalendarDays, Check, MapPin, Orbit, Plus, Ticket, Users } from 'lucide-react';
import { request } from './api';
import { Account, CheckIn, TicketDetails } from './Account';
import { EventForm } from './EventForm';
import { EventReport } from './EventReport';
import { Artwork, Catalog, dateLabel, timeLabel } from './Catalog';

const accountPages = ['login', 'signup', 'activation', 'recovery', 'activate', 'reset'];
const managers = ['ORGANIZER', 'MODERATOR', 'ADMIN'];
const statuses = { PUBLISHED: 'Опубліковано', DRAFT: 'Чернетка', CANCELLED: 'Скасовано', COMPLETED: 'Завершено' };
const getRoute = () => location.hash || '#/events';

function Header({ page, user, onLogout }) {
  return <header>
    <a className="brand" href="#/events"><span className="brand-icon"><Orbit size={25}/></span>UniEvents<span className="brand-dot">.</span></a>
    <nav aria-label="Основна навігація">
      <a className={page === 'events' ? 'active' : ''} href="#/events">Усі події</a>
      {user?.role === 'PARTICIPANT' && <a className={page === 'mine' ? 'active' : ''} href="#/mine">Мої події</a>}
      {managers.includes(user?.role) && <a className={page === 'manage' ? 'active' : ''} href="#/manage">Організатору</a>}
    </nav>
    {user ? <div className="account-state"><span>{user.name}</span><button className="secondary" onClick={onLogout}>Вийти</button></div>
      : <a className="secondary" href="#/login">Увійти</a>}
  </header>;
}

function EventDetails({ event, registration, user, busy, act }) {
  const started = Date.parse(event.date) <= Date.now();
  const full = event.participants >= event.capacity;
  const open = event.status === 'PUBLISHED' && !started;
  return <section className="detail">
    <a href="#/events" className="back"><ArrowLeft size={17}/>До всіх подій</a>
    <div className="detail-grid">
      <div><Artwork event={event}/><span className="pill">{event.category}</span><h1>{event.title}</h1>
        <p className="description">{event.description}</p><p className="muted">Організатор · {event.organizer}</p></div>
      <aside>
        <h2>{dateLabel(event.date)}</h2>
        <p className="meta"><CalendarDays/>{timeLabel(event.date)} – {dateLabel(event.endsAt)}, {timeLabel(event.endsAt)}</p>
        <p className="meta"><MapPin/>{event.location}</p>
        <p className="meta"><Users/>{event.capacity - event.participants} з {event.capacity} місць вільні</p>
        <hr/>
        {registration ? <>
          <p className="success"><Check/>{registration.status === 'PENDING' ? 'Ви у списку очікування' : 'Ви зареєстровані'}</p>
          {registration.ticket && <TicketDetails key={registration.ticket.id} id={registration.ticket.id} checkedInAt={registration.ticket.checkedInAt}/>}
          <button className="secondary" disabled={busy || Boolean(registration.ticket?.checkedInAt)}
            onClick={() => act('/registrations/' + registration.id, 'DELETE', null, 'Реєстрацію скасовано')}>Скасувати участь</button>
        </> : open && !user ? <a className="primary" href="#/login">Увійти для реєстрації<ArrowUpRight size={18}/></a>
          : open && user.role === 'PARTICIPANT' ? <button className="primary" disabled={busy}
            onClick={() => act('/registrations', 'POST', { eventId: event.id, waitlist: full },
              result => result.status === 'PENDING' ? 'Вас додано до списку очікування' : 'Ви зареєстровані. До зустрічі!')}>
            {full ? 'До списку очікування' : 'Зареєструватися'}<Ticket size={18}/></button>
          : <p className="muted">{open ? 'Реєстрація доступна учасникам.' : 'Реєстрацію закрито.'}</p>}
      </aside>
    </div>
  </section>;
}

function Manage({ events, busy, onDelete }) {
  return <section className="manage">
    <div className="section-top">
      <div><h1>Керування подіями</h1><p className="muted">Події, доступні для редагування у вашому обліковому записі.</p></div>
      <a href="#/new" className="primary"><Plus size={18}/>Створити подію</a>
    </div>
    <div className="manage-list">
      {events.map(event => <article key={event.id}>
        <div className={'date-tile ' + event.tone}><strong>{new Date(event.date).getDate()}</strong><span>{dateLabel(event.date).split(' ').at(-1)}</span></div>
        <div className="manage-title"><h3>{event.title}</h3><p>{statuses[event.status]} · {event.participants} / {event.capacity} учасників</p></div>
        <a className="secondary" href={'#/edit/' + event.id}>Редагувати</a>
        <button className="delete" disabled={busy || event.participants > 0} onClick={() => onDelete(event)}>Видалити</button>
      </article>)}
      {!events.length && <p className="empty">У вас поки що немає подій.</p>}
    </div>
  </section>;
}

export default function App() {
  const [route, setRoute] = useState(getRoute);
  const [state, setState] = useState({ user: null, events: [], registrations: [], managed: [], lookups: { categories: [], venues: [] } });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [directEvent, setDirectEvent] = useState(null);
  const [, page = 'events', id, token] = route.split('/');
  const { user, events, registrations, managed, lookups } = state;
  const registration = registrations.find(item => item.eventId === id);
  const selected = [registration?.event, ...events, ...managed, directEvent].find(item => item?.id === id);
  const owned = managed.find(item => item.id === id);
  const canManage = managers.includes(user?.role);

  async function load() {
    setLoading(true);
    setError('');
    try {
      const [session, catalog, dictionaries] = await Promise.all([request('/auth/session'), request('/events'), request('/lookups')]);
      const user = session.user;
      const [registrations, managed] = await Promise.all([
        user?.role === 'PARTICIPANT' ? request('/registrations') : [],
        managers.includes(user?.role) ? request('/events/managed') : [],
      ]);
      setState({ user, events: catalog, lookups: dictionaries, registrations, managed });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    function routeChanged() {
      setRoute(getRoute());
      setError('');
      window.scrollTo(0, 0);
    }
    addEventListener('hashchange', routeChanged);
    return () => removeEventListener('hashchange', routeChanged);
  }, []);

  useEffect(() => {
    if (loading || page !== 'event' || !id || selected) return;
    const controller = new AbortController();
    request('/events/' + encodeURIComponent(id), { signal: controller.signal })
      .then(setDirectEvent)
      .catch(failure => { if (failure.name !== 'AbortError') setError(failure.message); });
    return () => controller.abort();
  }, [loading, page, id, selected]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(''), 5000);
    return () => clearTimeout(timer);
  }, [notice]);

  async function mutate(path, method, data) {
    const result = await request(path, { method, ...(data ? { body: JSON.stringify(data) } : {}) });
    await load();
    return result;
  }

  async function act(path, method, data, message) {
    setBusy(true);
    setError('');
    try {
      const result = await mutate(path, method, data);
      if (message) setNotice(typeof message === 'function' ? message(result) : message);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  const protectedPage = (page === 'mine' && user?.role !== 'PARTICIPANT') ||
    (['manage', 'new', 'edit', 'report'].includes(page) && !canManage);
  return <>
    <Header page={page} user={user} onLogout={async () => {
      await act('/auth/logout', 'POST', null, 'Ви вийшли з акаунта');
      location.hash = '#/events';
    }}/>
    <main>
      {notice && <div className="toast" role="status"><Check size={18}/>{notice}</div>}
      {error && <div className="error-banner" role="alert">{error}<button onClick={load}>Оновити дані</button></div>}
      {loading ? <div className="empty" role="status">Завантажуємо дані…</div> : protectedPage ?
        <div className="empty"><p>{user ? 'Ця сторінка недоступна для вашої ролі.' : 'Для перегляду сторінки потрібно увійти.'}</p>
          {!user && <a href="#/login" className="primary">До входу</a>}</div> : <>
        {accountPages.includes(page) && <Account key={route} page={page} id={id} token={token} onLogin={async () => {
          await load();
          location.hash = '#/events';
          setNotice('Ви увійшли до UniEvents');
        }}/>}
        {['events', 'mine'].includes(page) && <Catalog key={page} mine={page === 'mine'}
          events={page === 'mine' ? registrations.map(item => item.event) : events} registrations={registrations}
          categories={lookups.categories}/>}
        {page === 'event' && (selected ? <EventDetails event={selected} registration={registration} user={user} busy={busy} act={act}/>
          : <div className="empty"><a href="#/events">До каталогу</a></div>)}
        {page === 'manage' && <Manage events={managed} busy={busy} onDelete={event => {
          if (confirm('Видалити подію «' + event.title + '»?')) act('/events/' + event.id, 'DELETE', null, 'Подію видалено');
        }}/>}
        {page === 'report' && (owned ? <EventReport key={id} event={owned}/> :
          <div className="empty">Подію не знайдено або бракує прав. <a href="#/manage">До керування подіями</a></div>)}
        {['new', 'edit'].includes(page) && <section className="form-page">
          <a className="back" href="#/manage"><ArrowLeft size={17}/>До керування подіями</a>
          <h1>{page === 'edit' ? 'Редагування події' : 'Створення події'}</h1>
          {page === 'edit' && !owned ? <p>Подію не знайдено або бракує прав.</p> : <>
            {owned && <a className="secondary" href={'#/report/' + id}>Звіт за подією</a>}
            <EventForm key={route} event={owned} lookups={lookups} onSave={async values => {
              await mutate('/events' + (owned ? '/' + id : ''), owned ? 'PATCH' : 'POST', values);
              setNotice('Подію збережено');
              location.hash = '#/manage';
            }}/>
            {owned?.status === 'PUBLISHED' && <CheckIn key={id} eventId={id}/>}
          </>}
        </section>}
        {![...accountPages, 'events', 'mine', 'event', 'manage', 'new', 'edit', 'report'].includes(page) &&
          <div className="empty">Сторінку не знайдено. <a href="#/events">Повернутися до подій</a></div>}
      </>}
    </main>
    <footer><a className="brand" href="#/events">UniEvents.</a><small>Університетські заходи</small></footer>
  </>;
}
