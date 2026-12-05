import React, { useEffect, useState } from 'react';
import { ArrowLeft, Download } from 'lucide-react';
import { request } from './api';

const metrics = [
  ['registrations', 'Усього реєстрацій'],
  ['confirmed', 'Підтверджено'],
  ['pending', 'У списку очікування'],
  ['attended', 'Відмічено на вході'],
  ['cancelled', 'Скасовано'],
  ['feedbackCount', 'Кількість відгуків'],
  ['averageRating', 'Середня оцінка'],
];
const number = new Intl.NumberFormat('uk-UA', { maximumFractionDigits: 2 });

export function EventReport({ event }) {
  const [report, setReport] = useState(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const path = '/events/' + event.id + '/report';

  useEffect(() => {
    const controller = new AbortController();
    request(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setReport(data); })
      .catch(failure => {
        if (!controller.signal.aborted) setError(failure.message);
      });
    return () => controller.abort();
  }, [path, retry]);

  return <section className="form-page">
    <a className="back" href={'#/edit/' + event.id}><ArrowLeft size={17}/>До редагування події</a>
    <h1>Звіт за подією</h1>
    <h2>{report?.title ?? event.title}</h2>
    {error ? <div className="error-banner" role="alert">{error}
      <button onClick={() => { setError(''); setRetry(attempt => attempt + 1); }}>Повторити</button>
    </div> : !report ? <p role="status">Завантажуємо звіт…</p> : <div className="report-panel">
      <dl>{metrics.map(([key, label]) => <div key={key}>
        <dt>{label}</dt><dd>{report[key] == null ? 'Немає відгуків' : number.format(report[key])}</dd>
      </div>)}</dl>
      <a className="primary" href={'/api/v1' + path + '.csv'}><Download size={16}/>Завантажити CSV</a>
    </div>}
  </section>;
}
