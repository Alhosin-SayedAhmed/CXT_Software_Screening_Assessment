// ============================================================
// إعدادات الموقع — غيّر القيم دي بس
// ============================================================
// القيم دي بتلاقيها في Supabase ← Project Settings ← API Keys (أو Data API)
// المفتاح ده "عام" ومعمول عشان يتحط في الموقع، والداتا محمية بقواعد Row Level Security.
// أوعى تحط هنا مفتاح service_role أو secret أبداً.
window.APP_CONFIG = {
  SUPABASE_URL: 'https://jdjkmicbpobilyilynwl.supabase.co',
  SUPABASE_KEY: 'sb_publishable_TKGSOhc4SIJ7yo-DZD0-eg_HNcRP2EH',

  // اسم المتجر ولينكه (بيظهروا في صفحة التتبع)
  STORE_NAME: 'ZeroCut',
  STORE_URL: 'https://www.zerocut.shop',

  // رقم واتساب المتجر: بيظهر للعميل زرار "كلمنا واتساب". سيبه فاضي '' لو مش عاوزه يظهر.
  STORE_WHATSAPP: '201035056187',
};
