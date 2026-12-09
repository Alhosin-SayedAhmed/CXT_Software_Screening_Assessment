// اختبارات استقبال الطلبات من EasyOrders:
// بنشغّل نفس كود الـ Edge Function (supabase/functions/easyorders-webhook/index.ts) جوه Node
// على داتابيس Postgres للتجربة.
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { Client } = require('pg');
const { TEST_DB, read, resetDb } = require('./helpers');

const SECRET = 'test-secret-from-easyorders';
const FN_URL = 'https://demo.supabase.co/functions/v1/easyorders-webhook';
let pg;
let handle;
let toWhatsAppNumber;
const ENV = {};
let sqlClose;

before(async () => {
  pg = new Client({ connectionString: TEST_DB });
  await pg.connect();
  await resetDb(pg);

  // نفس الكود بالظبط، بس بنبدّل الحاجات الخاصة بـ Deno عشان يشتغل في Node
  Object.assign(ENV, { SUPABASE_DB_URL: TEST_DB, EASYORDERS_WEBHOOK_SECRET: SECRET });
  globalThis.Deno = { env: { get: (k) => ENV[k] } };
  const src = read('supabase/functions/easyorders-webhook/index.ts');
  assert.ok(src.includes("from 'npm:postgres@3.4.5'") && src.includes('Deno.serve(handle);'));
  const nodeSrc = src
    .replace("from 'npm:postgres@3.4.5'", "from 'postgres'")
    .replace('Deno.serve(handle);', 'export const __sql = sql;');
  const tmp = path.join(__dirname, '.tmp-webhook.mjs');
  fs.writeFileSync(tmp, nodeSrc);
  const mod = await import(tmp);
  fs.unlinkSync(tmp);
  handle = mod.handle;
  toWhatsAppNumber = mod.toWhatsAppNumber;
  sqlClose = () => mod.__sql.end();
});

after(async () => { await sqlClose(); await pg.end(); });

const post = (body, headers = { secret: SECRET }) =>
  handle(new Request(FN_URL, { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: typeof body === 'string' ? body : JSON.stringify(body) }));
const order = async (ref) =>
  (await pg.query('SELECT * FROM public.orders WHERE easyorders_id = $1 OR order_number = $1', [ref])).rows[0];

// شكل الطلب الجديد زي ما في توثيق EasyOrders
const NEW_ORDER = {
  id: 'a1b2c3d4-0000-4000-8000-000000000001',
  created_at: '2026-12-01T10:00:00Z',
  status: 'pending',
  payment_method: 'cod',
  full_name: 'محمد سعيد',
  phone: '01012345678',
  government: 'Cairo',
  address: 'Nasr City',
  cart_items: [
    { product_id: 'p1', variant_id: 'v1', price: 750, quantity: 2, product: { name: 'باور بانك 20000' } },
    { product_id: 'p2', price: 120, quantity: 1, product: { name: 'كابل Type-C' } },
  ],
};

test('GET shows the function is running', async () => {
  const res = await handle(new Request(FN_URL));
  assert.equal(res.status, 200);
});

test('rejects requests without the right secret', async () => {
  assert.equal((await post(NEW_ORDER, {})).status, 401);
  assert.equal((await post(NEW_ORDER, { secret: 'wrong' })).status, 401);
  assert.equal(await order(NEW_ORDER.id), undefined, 'nothing saved');
});

test('new EasyOrders order is created automatically', async () => {
  const res = await post(NEW_ORDER);
  assert.equal(res.status, 200);
  assert.equal((await res.json()).results[0].result, 'created');
  const o = await order(NEW_ORDER.id);
  assert.equal(o.source, 'easyorders');
  assert.equal(o.customer_name, 'محمد سعيد');
  assert.equal(o.phone, '01012345678');
  assert.equal(o.product, 'باور بانك 20000 ×2، كابل Type-C');
  assert.equal(o.stage, 'received');
});

test('the same order sent twice is not duplicated', async () => {
  const res = await post(NEW_ORDER);
  assert.equal(res.status, 200);
  const { rows } = await pg.query('SELECT count(*)::int AS n FROM public.orders WHERE easyorders_id = $1', [NEW_ORDER.id]);
  assert.equal(rows[0].n, 1);
});

test('customer can track the auto-created order by its EasyOrders number', async () => {
  const { rows } = await pg.query('SELECT public.track_order($1) AS o', [NEW_ORDER.id]);
  assert.equal(rows[0].o.stage, 'received');
  assert.equal(rows[0].o.customer_name, undefined);
});

test('status change in EasyOrders moves the stage forward, never backward', async () => {
  // المصنع حرّك الطلب لـ "جاري التصنيع" بإيده
  await pg.query("UPDATE public.orders SET stage = 'manufacturing' WHERE easyorders_id = $1", [NEW_ORDER.id]);

  // EasyOrders: confirmed (مش في جدول التحويل) ← المرحلة متتغيرش
  let res = await post({ event_type: 'order-status-update', order_id: NEW_ORDER.id, old_status: 'pending', new_status: 'confirmed' });
  assert.equal(res.status, 200);
  assert.equal((await order(NEW_ORDER.id)).stage, 'manufacturing');

  // EasyOrders: shipped ← جاري الشحن
  res = await post({ event_type: 'order-status-update', order_id: NEW_ORDER.id, old_status: 'confirmed', new_status: 'shipped' });
  assert.equal((await res.json()).results[0].result, 'stage -> shipping');
  assert.equal((await order(NEW_ORDER.id)).stage, 'shipping');

  // رسالة قديمة متأخرة (pending) مش بترجّع المرحلة
  await post({ event_type: 'order-status-update', order_id: NEW_ORDER.id, old_status: 'x', new_status: 'pending' });
  assert.equal((await order(NEW_ORDER.id)).stage, 'shipping');

  // delivered ← تم التوصيل
  await post({ event_type: 'order-status-update', order_id: NEW_ORDER.id, old_status: 'shipped', new_status: 'delivered' });
  assert.equal((await order(NEW_ORDER.id)).stage, 'delivered');

  const { rows } = await pg.query('SELECT h.stage FROM public.stage_history h JOIN public.orders o ON o.id = h.order_id WHERE o.easyorders_id = $1 ORDER BY h.id', [NEW_ORDER.id]);
  assert.deepEqual(rows.map((r) => r.stage), ['received', 'manufacturing', 'shipping', 'delivered']);
});

test('status update for an order we never saw creates it', async () => {
  const res = await post({ event_type: 'order-status-update', order_id: 'old-order-77', old_status: 'pending', new_status: 'paid' });
  assert.equal(res.status, 200);
  const o = await order('old-order-77');
  assert.equal(o.stage, 'received');
  assert.equal(o.source, 'easyorders');
});

test('a visible order number in the payload is used as the order number', async () => {
  await post({ ...NEW_ORDER, id: 'uuid-with-short', short_id: '#10501' });
  const o = await order('uuid-with-short');
  assert.equal(o.order_number, '10501');
  const { rows } = await pg.query("SELECT public.track_order('10501') AS a, public.track_order('uuid-with-short') AS b");
  assert.equal(rows[0].a.order_number, '10501');
  assert.equal(rows[0].b.order_number, '10501');
});

test('an order added by hand first is linked, not duplicated', async () => {
  await pg.query("INSERT INTO public.orders (order_number, product, stage) VALUES ('10600', 'يدوي', 'preparing')");
  await post({ ...NEW_ORDER, id: 'uuid-10600', short_id: '10600' });
  const { rows } = await pg.query("SELECT * FROM public.orders WHERE order_number = '10600'");
  assert.equal(rows.length, 1);
  assert.equal(rows[0].easyorders_id, 'uuid-10600');
  assert.equal(rows[0].product, 'يدوي', 'keeps what you typed');
  assert.equal(rows[0].customer_name, 'محمد سعيد', 'fills empty fields');
  assert.equal(rows[0].stage, 'preparing');
});

test('payload wrapped in "data" works', async () => {
  await post({ event: 'order-created', data: { ...NEW_ORDER, id: 'wrapped-1' } });
  assert.equal((await order('wrapped-1')).customer_name, 'محمد سعيد');
});

test('bad input is rejected without crashing', async () => {
  assert.equal((await post('not json')).status, 400);
  assert.equal((await post([])).status, 400);
  const res = await post({ hello: 'world' });
  assert.equal(res.status, 200);
  assert.equal((await res.json()).results[0].result, 'ignored: no order id');
});

test('every message is logged for troubleshooting', async () => {
  const { rows } = await pg.query('SELECT event, result, payload FROM public.easyorders_webhook_log ORDER BY id');
  assert.ok(rows.length >= 8);
  assert.ok(rows.some((r) => r.result.startsWith('created') && r.payload.full_name === 'محمد سعيد'));
  assert.ok(rows.some((r) => r.event === 'order-status-update' && /shipped/.test(r.result)));
});

test('visitors and the website cannot call the import function or read the log', async () => {
  for (const role of ['anon', 'authenticated']) {
    await pg.query('BEGIN');
    await pg.query(`SET LOCAL ROLE ${role}`);
    await assert.rejects(pg.query("SELECT public.easyorders_ingest('{\"id\":\"hack\"}')"), /permission denied/);
    await pg.query('ROLLBACK');
  }
  await pg.query('BEGIN');
  await pg.query('SET LOCAL ROLE anon');
  await assert.rejects(pg.query('SELECT * FROM public.easyorders_webhook_log'), /permission denied/);
  await pg.query('ROLLBACK');
});

// ---------- الإلغاء ----------
test('cancelling in EasyOrders cancels the order here, and un-cancelling restores it', async () => {
  const id = 'cancel-me-1';
  await post({ ...NEW_ORDER, id });
  await pg.query("UPDATE public.orders SET stage = 'manufacturing' WHERE easyorders_id = $1", [id]);

  let res = await post({ event_type: 'order-status-update', order_id: id, old_status: 'confirmed', new_status: 'canceled' });
  assert.equal((await res.json()).results[0].result, 'cancelled');
  let o = await order(id);
  assert.ok(o.cancelled_at, 'cancelled');
  assert.equal(o.stage, 'manufacturing', 'stage kept');

  // العميل بيشوف إنه اتلغى
  const { rows } = await pg.query('SELECT public.track_order($1) AS o', [id]);
  assert.ok(rows[0].o.cancelled_at);

  // نفس رسالة الإلغاء تاني متغيّرش وقت الإلغاء
  await post({ event_type: 'order-status-update', order_id: id, old_status: 'canceled', new_status: 'cancelled' });
  assert.equal(String((await order(id)).cancelled_at), String(o.cancelled_at));

  // رجع من الإلغاء
  res = await post({ event_type: 'order-status-update', order_id: id, old_status: 'canceled', new_status: 'confirmed' });
  assert.equal((await res.json()).results[0].result, 'restored');
  o = await order(id);
  assert.equal(o.cancelled_at, null);
  assert.equal(o.stage, 'manufacturing');

  // اتلغى تاني، وبعدين اتشحن ← يرجع ويتنقل للشحن
  await post({ event_type: 'order-status-update', order_id: id, new_status: 'cancelled' });
  assert.ok((await order(id)).cancelled_at);
  await post({ event_type: 'order-status-update', order_id: id, new_status: 'shipped' });
  o = await order(id);
  assert.equal(o.cancelled_at, null);
  assert.equal(o.stage, 'shipping');
});

test('an order that arrives already cancelled is saved as cancelled', async () => {
  await post({ ...NEW_ORDER, id: 'born-cancelled', status: 'canceled' });
  const o = await order('born-cancelled');
  assert.ok(o.cancelled_at);
  assert.equal(o.stage, 'received');
});

test('admin list and counts treat cancelled orders separately', async () => {
  const counts = Object.fromEntries((await pg.query('SELECT * FROM public.admin_order_counts()')).rows.map((r) => [r.stage, r.n]));
  assert.ok(counts.cancelled >= 1);
  const cancelled = (await pg.query("SELECT order_number, cancelled_at FROM public.admin_list_orders('', 'cancelled')")).rows;
  assert.ok(cancelled.length >= 1 && cancelled.every((r) => r.cancelled_at));
  const received = (await pg.query("SELECT cancelled_at FROM public.admin_list_orders('', 'received')")).rows;
  assert.ok(received.every((r) => r.cancelled_at === null), 'cancelled orders not under a stage');
  const all = (await pg.query("SELECT 1 FROM public.admin_list_orders('', '')")).rows.length;
  const total = (await pg.query('SELECT count(*)::int AS n FROM public.orders')).rows[0].n;
  assert.equal(all, total);
});

// ---------- رسالة الواتساب ----------
test('Egyptian phone numbers are converted for WhatsApp', () => {
  assert.equal(toWhatsAppNumber('01012345678'), '201012345678');
  assert.equal(toWhatsAppNumber('+20 101 234 5678'), '201012345678');
  assert.equal(toWhatsAppNumber('00201012345678'), '201012345678');
  assert.equal(toWhatsAppNumber('1012345678'), '201012345678');
  assert.equal(toWhatsAppNumber('966501234567'), '966501234567');
  assert.equal(toWhatsAppNumber('0123'), '');
  assert.equal(toWhatsAppNumber(''), '');
});

test('WhatsApp stays off until Meta details are added', async () => {
  const calls = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (...a) => { calls.push(a); return new Response('{}'); };
  try {
    await post({ ...NEW_ORDER, id: 'wa-off-1' });
  } finally { globalThis.fetch = realFetch; }
  assert.equal(calls.length, 0);
  const { rows } = await pg.query("SELECT 1 FROM public.whatsapp_log WHERE order_ref = 'wa-off-1'");
  assert.equal(rows.length, 0);
});

test('a new order sends one WhatsApp template message with the tracking link', async () => {
  Object.assign(ENV, { WHATSAPP_TOKEN: 'meta-token', WHATSAPP_PHONE_NUMBER_ID: '1234567890' });
  const calls = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init, body: JSON.parse(init.body) });
    return new Response(JSON.stringify({ messages: [{ id: 'wamid.TEST' }] }), { status: 200 });
  };
  try {
    await post({ ...NEW_ORDER, id: 'uuid-wa-1', short_id: '20001', full_name: 'أحمد\nعلي' });
    // نفس الطلب تاني، أو تحديث حالة، أو طلب ملغي ← مفيش رسايل زيادة
    await post({ ...NEW_ORDER, id: 'uuid-wa-1', short_id: '20001' });
    await post({ event_type: 'order-status-update', order_id: 'uuid-wa-1', new_status: 'shipped' });
    await post({ ...NEW_ORDER, id: 'uuid-wa-cancelled', status: 'canceled' });
  } finally { globalThis.fetch = realFetch; }

  assert.equal(calls.length, 1);
  const c = calls[0];
  assert.equal(c.url, 'https://graph.facebook.com/v23.0/1234567890/messages');
  assert.equal(c.init.headers.Authorization, 'Bearer meta-token');
  assert.equal(c.body.to, '201012345678');
  assert.equal(c.body.template.name, 'order_tracking');
  assert.equal(c.body.template.language.code, 'ar');
  assert.deepEqual(c.body.template.components[0].parameters.map((p) => p.text), [
    'أحمد علي',
    '20001',
    'باور بانك 20000 ×2، كابل Type-C',
    'https://track.zerocut.shop/track/20001',
  ]);
  const { rows } = await pg.query("SELECT status, detail, to_phone FROM public.whatsapp_log WHERE order_ref = '20001'");
  assert.deepEqual(rows, [{ status: 'sent', detail: 'wamid.TEST', to_phone: '201012345678' }]);
});

test('a WhatsApp failure is logged and never blocks the order', async () => {
  const realFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(JSON.stringify({ error: { message: 'Template name does not exist' } }), { status: 404 });
  let res;
  try {
    res = await post({ ...NEW_ORDER, id: 'uuid-wa-2', short_id: '20002' });
    await post({ ...NEW_ORDER, id: 'uuid-wa-3', short_id: '20003', phone: '123' });
    globalThis.fetch = async () => { throw new Error('network down'); };
    await post({ ...NEW_ORDER, id: 'uuid-wa-4', short_id: '20004' });
  } finally {
    globalThis.fetch = realFetch;
    delete ENV.WHATSAPP_TOKEN;
    delete ENV.WHATSAPP_PHONE_NUMBER_ID;
  }
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.deepEqual(body.results, [{ result: 'created', order: '20002' }], 'no customer data echoed back');
  assert.ok(await order('uuid-wa-2'));
  const { rows } = await pg.query("SELECT order_ref, status, detail FROM public.whatsapp_log WHERE order_ref IN ('20002','20003','20004') ORDER BY id");
  assert.deepEqual(rows.map((r) => [r.order_ref, r.status]), [['20002', 'failed'], ['20003', 'skipped'], ['20004', 'failed']]);
  assert.match(rows[0].detail, /404 Template name does not exist/);
  assert.match(rows[2].detail, /network down/);
});

test('visitors cannot read the WhatsApp log', async () => {
  await pg.query('BEGIN');
  await pg.query('SET LOCAL ROLE anon');
  await assert.rejects(pg.query('SELECT * FROM public.whatsapp_log'), /permission denied/);
  await pg.query('ROLLBACK');
});
