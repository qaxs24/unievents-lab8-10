let csrfToken = '';

export async function request(path, options = {}) {
  const method = options.method ?? 'GET';
  const headers = { ...options.headers };
  if (options.body) headers['Content-Type'] = 'application/json';
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) headers['X-CSRFToken'] = csrfToken;
  const response = await fetch('/api/v1' + path, { credentials: 'same-origin', ...options, headers });
  if (response.status === 204) return null;
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error('Сервер не повернув дані. Перевірте, чи запущено бекенд.');
  }
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.message || 'Не вдалося виконати запит.');
    error.status = response.status;
    error.details = data.details;
    throw error;
  }
  if (data?.csrfToken) csrfToken = data.csrfToken;
  return data;
}
