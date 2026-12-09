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
      results.push(row.r);
    }
    return json(200, { ok: true, results });
  } catch (err) {
    console.error('easyorders-webhook failed:', err);
    return json(500, { error: 'database error' });
  }
}

Deno.serve(handle);
