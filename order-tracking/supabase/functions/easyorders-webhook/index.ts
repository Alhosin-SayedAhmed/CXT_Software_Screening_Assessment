// ============================================================
// Supabase Edge Function: استقبال الطلبات أوتوماتيك من EasyOrders
// ------------------------------------------------------------
// EasyOrders بتبعت هنا كل طلب جديد وكل تغيير في حالة الطلب،
// والدالة بتضيفه في جدول orders أو تحدّثه.
//
// الإعداد (التفاصيل في README):
//   1) اعمل الدالة باسم easyorders-webhook والصق الملف ده
//   2) اقفل "Verify JWT" من إعدادات الدالة
//   3) حط الـ Secret اللي EasyOrders اديتهولك في EASYORDERS_WEBHOOK_SECRET
//
// رسالة واتساب أوتوماتيك للعميل لما طلب جديد يوصل (اختياري، مقفولة لحد ما تحط):
//   WHATSAPP_TOKEN            التوكن من Meta
//   WHATSAPP_PHONE_NUMBER_ID  الـ Phone number ID من Meta
//   WHATSAPP_TEMPLATE         اسم القالب (لو مش محطوط: order_tracking)
//   WHATSAPP_TEMPLATE_LANG    لغة القالب (لو مش محطوط: ar)
//   TRACK_SITE_URL            لينك موقع التتبع (لو مش محطوط: https://track.zerocut.shop)
// ============================================================
import postgres from 'npm:postgres@3.4.5';

// SUPABASE_DB_URL بيبقى موجود لوحده في كل Edge Function
const sql = postgres(Deno.env.get('SUPABASE_DB_URL'), { prepare: false, max: 1 });

const json = (status, body) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

// مقارنة الـ secret بطريقة آمنة
async function sameSecret(a, b) {
  const hash = async (s) => new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)));
  const [x, y] = await Promise.all([hash(a), hash(b)]);
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

const env = (k, fallback = '') => Deno.env.get(k) || fallback;

// 01012345678 أو +20 10 1234 5678 أو 00201012345678  ←  201012345678
export function toWhatsAppNumber(phone) {
  let d = String(phone || '').replace(/\D/g, '');
  if (d.startsWith('00')) d = d.slice(2);
  if (/^01\d{9}$/.test(d)) return '2' + d;
  if (/^1\d{9}$/.test(d)) return '20' + d;
  if (/^\d{10,15}$/.test(d) && !d.startsWith('0')) return d;
  return '';
}

// واتساب مش بيقبل سطور جديدة أو مسافات كتير جوه متغيّرات القالب
const oneLine = (s, max) => String(s || '').replace(/[\r\n\t]+/g, ' ').replace(/ {2,}/g, ' ').trim().slice(0, max);

async function logWhatsApp(order, to, status, detail) {
  try {
    await sql`insert into public.whatsapp_log (order_ref, to_phone, status, detail)
              values (${order || ''}, ${to || ''}, ${status}, ${String(detail || '').slice(0, 500)})`;
  } catch (err) {
    console.error('whatsapp_log insert failed:', err);
  }
}

// بتبعت رسالة "طلبك وصلنا" للعميل. أي مشكلة هنا مش بتوقف استقبال الطلب.
async function sendWhatsApp(r) {
  const token = env('WHATSAPP_TOKEN');
  const phoneId = env('WHATSAPP_PHONE_NUMBER_ID');
  if (!token || !phoneId) return; // الخاصية مقفولة
  if (!r || !r.created || r.cancelled) return; // للطلبات الجديدة بس

  const to = toWhatsAppNumber(r.phone);
  if (!to) return logWhatsApp(r.order, r.phone, 'skipped', 'رقم الموبايل مش مفهوم');

  const site = env('TRACK_SITE_URL', 'https://track.zerocut.shop').replace(/\/+$/, '');
  const params = [
    oneLine(r.customer_name, 60) || 'عميلنا',
    oneLine(r.order, 50),
    oneLine(r.product, 500) || '-',
    `${site}/track/${encodeURIComponent(r.order)}`,
  ];
  const body = {
    messaging_product: 'whatsapp',
    to,
    type: 'template',
    template: {
      name: env('WHATSAPP_TEMPLATE', 'order_tracking'),
      language: { code: env('WHATSAPP_TEMPLATE_LANG', 'ar') },
      components: [{ type: 'body', parameters: params.map((text) => ({ type: 'text', text })) }],
    },
  };
  try {
    const res = await fetch(`https://graph.facebook.com/${env('WHATSAPP_API_VERSION', 'v23.0')}/${phoneId}/messages`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(10000),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) await logWhatsApp(r.order, to, 'sent', data?.messages?.[0]?.id);
    else await logWhatsApp(r.order, to, 'failed', `${res.status} ${data?.error?.message || ''}`);
  } catch (err) {
    await logWhatsApp(r.order, to, 'failed', err?.message || String(err));
  }
}

export async function handle(req) {
  // تفتح اللينك في المتصفح؟ هتشوف إن الدالة شغالة
  if (req.method === 'GET') return json(200, { ok: true, message: 'EasyOrders webhook is running' });
  if (req.method !== 'POST') return json(405, { error: 'method not allowed' });

  const expected = Deno.env.get('EASYORDERS_WEBHOOK_SECRET') || '';
  if (!expected) return json(500, { error: 'EASYORDERS_WEBHOOK_SECRET is not set' });

  // EasyOrders بتبعت الـ secret في header اسمه secret
  const given =
    req.headers.get('secret') ||
    req.headers.get('x-webhook-secret') ||
    new URL(req.url).searchParams.get('secret') ||
    '';
  if (!given || !(await sameSecret(given, expected))) return json(401, { error: 'bad secret' });

  let payload;
  try {
    payload = await req.json();
  } catch {
    return json(400, { error: 'invalid JSON' });
  }
  const list = Array.isArray(payload) ? payload : [payload];
  if (!list.length || list.some((p) => !p || typeof p !== 'object' || Array.isArray(p))) {
    return json(400, { error: 'expected a JSON object' });
  }

  try {
    const results = [];
    for (const p of list) {
      const [row] = await sql`select public.easyorders_ingest(${sql.json(p)}::jsonb) as r`;
      results.push({ result: row.r.result, order: row.r.order });
      await sendWhatsApp(row.r);
    }
    return json(200, { ok: true, results });
  } catch (err) {
    console.error('easyorders-webhook failed:', err);
    return json(500, { error: 'database error' });
  }
}

Deno.serve(handle);
