// أدوات مشتركة للاختبارات
const fs = require('fs');
const path = require('path');

// داتابيس للتجربة بس — الاختبارات بتمسح الجداول
const TEST_DB = process.env.TEST_DATABASE_URL || 'postgresql://tracker:tracker@localhost:5432/tracker_test';
const read = (f) => fs.readFileSync(path.join(__dirname, '..', f), 'utf8');

// بيمسح كل حاجة ويعمل الجداول من الأول (زي مشروع Supabase جديد)
async function resetDb(pg) {
  await pg.query(`DROP TABLE IF EXISTS public.whatsapp_log, public.stage_history, public.orders, public.admins, public.stages,
                  public.easyorders_status_map, public.easyorders_webhook_log CASCADE`);
  await pg.query('DROP SCHEMA IF EXISTS auth CASCADE');
  await pg.query(read('test/supabase-stub.sql'));
  // SUPABASE_AUTO_GRANTS=1 ← زي المشروع اللي متعلّم فيه "Grant API access to new tables automatically"
  if (process.env.SUPABASE_AUTO_GRANTS === '1') await pg.query(read('test/supabase-auto-grants.sql'));
  await pg.query(read('supabase/schema.sql'));
  await pg.query(read('supabase/schema.sql')); // تشغيله مرتين لازم يبقى آمن
}

module.exports = { TEST_DB, read, resetDb };
