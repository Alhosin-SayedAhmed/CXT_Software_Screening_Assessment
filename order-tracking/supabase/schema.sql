-- ============================================================
-- موقع تتبع الطلبات — إعداد Supabase
-- شغّل الملف ده مرة واحدة: Supabase ← SQL Editor ← New query ← الصق ← Run
-- آمن لو اتشغّل أكتر من مرة (مش بيمسح بيانات).
-- ============================================================

-- ---------- المراحل ----------
-- تقدر تعدّل الأسماء والوصف والترتيب من Table Editor ← stages
-- icon: clipboard, box, gear, shield, package, truck, home, check
create table if not exists public.stages (
  key         text primary key,
  position    integer not null,
  label       text not null,
  description text not null default '',
  icon        text not null default 'dot'
);

insert into public.stages (key, position, label, description, icon) values
  ('received',      1, 'تم استلام الطلب', 'وصلنا طلبك وتم تأكيده',        'clipboard'),
  ('preparing',     2, 'جاري التجهيز',    'بنجهز الخامات والمكونات',      'box'),
  ('manufacturing', 3, 'جاري التصنيع',    'طلبك على خط التصنيع دلوقتي',   'gear'),
  ('quality',       4, 'فحص الجودة',      'بنختبر المنتج قبل التغليف',    'shield'),
  ('completed',     5, 'تم الانتهاء',     'المنتج جاهز ومتغلف',           'package'),
  ('shipping',      6, 'جاري الشحن',      'الطلب مع شركة الشحن',          'truck'),
  ('delivered',     7, 'تم التوصيل',      'وصل الطلب للعميل',             'home')
on conflict (key) do nothing;

-- ---------- الطلبات ----------
create table if not exists public.orders (
  id            integer generated always as identity primary key,
  order_number  text not null unique check (length(order_number) between 1 and 50),
  customer_name text not null default '' check (length(customer_name) <= 100),
  phone         text not null default '' check (length(phone) <= 30),
  product       text not null default '' check (length(product) <= 200),
  note          text not null default '' check (length(note) <= 500),
  stage         text not null default 'received' references public.stages (key) on update cascade,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

-- سجل بكل مرحلة الطلب دخلها وإمتى (بيتملي أوتوماتيك)
create table if not exists public.stage_history (
  id         bigint generated always as identity primary key,
  order_id   integer not null references public.orders (id) on delete cascade,
  stage      text not null,
  changed_at timestamptz not null default now()
);

create index if not exists stage_history_order_id_idx on public.stage_history (order_id);
create index if not exists orders_updated_at_idx on public.orders (updated_at desc);

-- طلبات EasyOrders: رقم الطلب عندهم، ومصدر الطلب (manual = إضافة يدوية، easyorders = أوتوماتيك)
alter table public.orders add column if not exists easyorders_id text unique;
alter table public.orders add column if not exists source text not null default 'manual';
-- لو الطلب اتلغى: وقت الإلغاء. فاضي = الطلب شغال عادي.
alter table public.orders add column if not exists cancelled_at timestamptz;
-- آخر مرة اتبعت للعميل رسالة واتساب من زرار لوحة التحكم. فاضي = لسه ماتبعتلوش.
alter table public.orders add column if not exists whatsapp_sent_at timestamptz;

-- ---------- الأدمن ----------
-- مين مسموح له يدخل لوحة التحكم. ضيف نفسك بالسطر اللي في آخر الملف.
create table if not exists public.admins (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  created_at timestamptz not null default now()
);

create or replace function public.is_admin()
returns boolean language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.admins where user_id = auth.uid());
$$;

-- ---------- التحديث الأوتوماتيك ----------
create or replace function public.orders_set_updated_at()
returns trigger language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

-- بيسجّل المرحلة مع أي إضافة أو تغيير مرحلة — حتى لو من Table Editor
create or replace function public.orders_log_stage()
returns trigger language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'INSERT' or new.stage is distinct from old.stage then
    insert into public.stage_history (order_id, stage, changed_at) values (new.id, new.stage, now());
  end if;
  return new;
end $$;

drop trigger if exists orders_set_updated_at on public.orders;
create trigger orders_set_updated_at
  before update on public.orders
  for each row execute function public.orders_set_updated_at();

drop trigger if exists orders_log_stage on public.orders;
create trigger orders_log_stage
  after insert or update of stage on public.orders
  for each row execute function public.orders_log_stage();

-- ---------- صفحة العميل ----------
-- العميل مش بيقدر يقرا جدول الطلبات. بيسأل عن رقم طلب واحد بس،
-- وبيرجعله حالة الطلب من غير اسم أو تليفون.
create or replace function public.track_order(p_order_number text)
returns json language sql stable security definer set search_path = '' as $$
  select json_build_object(
    'order_number', o.order_number,
    'product',      o.product,
    'note',         o.note,
    'stage',        o.stage,
    'cancelled_at', o.cancelled_at,
    'updated_at',   o.updated_at,
    'history', coalesce((
      select json_agg(json_build_object('stage', h.stage, 'changed_at', h.changed_at) order by h.id)
      from public.stage_history h where h.order_id = o.id
    ), '[]'::json)
  )
  from public.orders o
  where o.order_number = left(regexp_replace(btrim(coalesce(p_order_number, '')), '^#', ''), 50)
     or o.easyorders_id = left(regexp_replace(btrim(coalesce(p_order_number, '')), '^#', ''), 100)
  limit 1;
$$;

-- ---------- لوحة التحكم ----------
-- الدوال دي بتشتغل بصلاحيات اللي مسجّل دخول، فغير الأدمن مش هيشوف حاجة.
create or replace function public.admin_list_orders(p_search text default '', p_stage text default '')
returns setof public.orders language sql stable set search_path = '' as $$
  select o.* from public.orders o
  where (coalesce(p_search, '') = ''
         or o.order_number  ilike '%' || replace(replace(replace(p_search, '\', '\\'), '%', '\%'), '_', '\_') || '%'
         or o.customer_name ilike '%' || replace(replace(replace(p_search, '\', '\\'), '%', '\%'), '_', '\_') || '%'
         or o.phone         ilike '%' || replace(replace(replace(p_search, '\', '\\'), '%', '\%'), '_', '\_') || '%'
         or o.easyorders_id ilike '%' || replace(replace(replace(p_search, '\', '\\'), '%', '\%'), '_', '\_') || '%')
    -- p_stage: فاضي = الكل، 'cancelled' = الملغي بس، 'wa_pending' = لسه مابعتلوش واتساب،
    -- غير كده = المرحلة دي من غير الملغي
    and (case when coalesce(p_stage, '') = '' then true
              when p_stage = 'cancelled' then o.cancelled_at is not null
              when p_stage = 'wa_pending' then o.whatsapp_sent_at is null and o.cancelled_at is null and o.phone <> ''
              else o.stage = p_stage and o.cancelled_at is null end)
  order by o.updated_at desc, o.id desc
  limit 500;
$$;

create or replace function public.admin_order_counts()
returns table (stage text, n integer) language sql stable set search_path = '' as $$
  select case when o.cancelled_at is not null then 'cancelled' else o.stage end, count(*)::integer
    from public.orders o group by 1
  union all
  select 'wa_pending', count(*)::integer from public.orders o
   where o.whatsapp_sent_at is null and o.cancelled_at is null and o.phone <> '';
$$;

-- ---------- استقبال الطلبات أوتوماتيك من EasyOrders ----------
-- لما حالة الطلب تتغيّر في EasyOrders، بنحرّك المرحلة هنا حسب الجدول ده.
-- تقدر تزوّد أو تعدّل من Table Editor ← easyorders_status_map.
-- المرحلة عمرها ما بترجع لورا (مثلاً لو الطلب في "جاري الشحن" مش هيرجع "تم استلام الطلب").
-- cancels = true: الحالة دي معناها إن الطلب اتلغى.
create table if not exists public.easyorders_status_map (
  easyorders_status text primary key,
  stage             text references public.stages (key) on update cascade
);
alter table public.easyorders_status_map alter column stage drop not null;
alter table public.easyorders_status_map add column if not exists cancels boolean not null default false;

insert into public.easyorders_status_map (easyorders_status, stage) values
  ('shipped',               'shipping'),
  ('shipping',              'shipping'),
  ('in_delivery',           'shipping'),
  ('out_for_delivery',      'shipping'),
  ('with_delivery_company', 'shipping'),
  ('delivered',             'delivered'),
  ('completed',             'delivered')
on conflict (easyorders_status) do nothing;

insert into public.easyorders_status_map (easyorders_status, stage, cancels) values
  ('canceled',  null, true),
  ('cancelled', null, true)
on conflict (easyorders_status) do nothing;

-- سجل بآخر الرسايل اللي جت من EasyOrders (عشان لو حاجة ماظبطتش نعرف ليه)
create table if not exists public.easyorders_webhook_log (
  id          bigint generated always as identity primary key,
  received_at timestamptz not null default now(),
  event       text,
  order_ref   text,
  result      text,
  payload     jsonb
);

-- بتستقبل رسالة EasyOrders وتضيف الطلب أو تحدّثه. بتتنادي من الـ Edge Function بس.
create or replace function public.easyorders_ingest(payload jsonb)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  -- بعض الرسايل بتبقى البيانات فيها جوه "data"
  p        jsonb := case when jsonb_typeof(payload -> 'data') = 'object' then payload || (payload -> 'data') else payload end;
  ev       text  := lower(coalesce(p ->> 'event_type', p ->> 'event', p ->> 'type', ''));
  eo_id    text  := left(nullif(btrim(coalesce(p ->> 'order_id', p ->> 'id', '')), ''), 100);
  num      text  := left(nullif(regexp_replace(btrim(coalesce(p ->> 'short_id', p ->> 'order_number', p ->> 'number', p ->> 'code', p ->> 'reference', '')), '^#', ''), ''), 50);
  eo_stat  text  := lower(nullif(btrim(coalesce(p ->> 'new_status', p ->> 'status', '')), ''));
  old_stat text  := lower(nullif(btrim(coalesce(p ->> 'old_status', '')), ''));
  cname    text  := left(btrim(coalesce(p ->> 'full_name', p ->> 'name', p ->> 'customer_name', '')), 100);
  cphone   text  := left(btrim(coalesce(p ->> 'phone', p ->> 'phone_number', p ->> 'customer_phone', '')), 30);
  items    jsonb := case when jsonb_typeof(p -> 'cart_items') = 'array' then p -> 'cart_items'
                         when jsonb_typeof(p -> 'items') = 'array' then p -> 'items' else '[]'::jsonb end;
  prod     text;
  target   text;
  cancel_it  boolean := false;
  restore_it boolean := false;
  existing public.orders;
  saved    public.orders;
  result   text;
begin
  select left(coalesce(string_agg(
           coalesce(it -> 'product' ->> 'name', it ->> 'name', it ->> 'title', it -> 'product' ->> 'title')
           || case when coalesce((it ->> 'quantity')::numeric, 1) > 1 then ' ×' || (it ->> 'quantity') else '' end,
           '، '), ''), 200)
    into prod
    from jsonb_array_elements(items) it
   where coalesce(it -> 'product' ->> 'name', it ->> 'name', it ->> 'title', it -> 'product' ->> 'title') is not null;

  if eo_stat is not null then
    select m.stage, m.cancels into target, cancel_it from public.easyorders_status_map m where m.easyorders_status = eo_stat;
    cancel_it := coalesce(cancel_it, false);
    -- الطلب يرجع من الإلغاء لو حالته اتغيّرت من "ملغي" لحاجة تانية، أو بقى في مرحلة معروفة (زي الشحن)
    restore_it := not cancel_it and (
      target is not null
      or exists (select 1 from public.easyorders_status_map m where m.easyorders_status = old_stat and m.cancels));
  end if;

  if eo_id is null and num is null then
    result := 'ignored: no order id';
  else
    select * into existing from public.orders o
     where (eo_id is not null and (o.easyorders_id = eo_id or o.order_number = left(eo_id, 50)))
        or (num is not null and o.order_number = num)
     order by (o.easyorders_id = eo_id) desc nulls last
     limit 1;

    if existing.id is null then
      insert into public.orders (order_number, easyorders_id, customer_name, phone, product, stage, source, cancelled_at)
      values (
        coalesce(num, left(eo_id, 50)), eo_id, cname, cphone, coalesce(prod, ''),
        coalesce(target, (select s.key from public.stages s order by s.position limit 1)),
        'easyorders', case when cancel_it then now() end)
      on conflict do nothing
      returning * into saved;
      result := case when saved.id is not null then 'created' else 'duplicate' end;
    else
      update public.orders o set
        easyorders_id = coalesce(o.easyorders_id, eo_id),
        customer_name = case when o.customer_name = '' then cname else o.customer_name end,
        phone         = case when o.phone = '' then cphone else o.phone end,
        product       = case when o.product = '' then coalesce(prod, '') else o.product end,
        stage = case
          when target is not null
           and (select s.position from public.stages s where s.key = target)
             > (select s.position from public.stages s where s.key = o.stage)
          then target else o.stage end,
        cancelled_at = case when cancel_it then coalesce(o.cancelled_at, now())
                            when restore_it then null
                            else o.cancelled_at end
      where o.id = existing.id
      returning * into saved;
      result := case
        when cancel_it and existing.cancelled_at is null then 'cancelled'
        when cancel_it then 'updated (already cancelled)'
        when restore_it and existing.cancelled_at is not null then 'restored'
        when target is null then 'updated'
        when (select o.stage from public.orders o where o.id = existing.id) = target and existing.stage <> target then 'stage -> ' || target
        else 'updated (stage unchanged)' end;
    end if;
  end if;

  insert into public.easyorders_webhook_log (event, order_ref, result, payload)
  values (nullif(ev, ''), coalesce(num, eo_id), result || coalesce(' [status: ' || eo_stat || ']', ''), payload);
  -- نحتفظ بآخر 500 رسالة بس
  delete from public.easyorders_webhook_log
   where id <= (select max(l.id) - 500 from public.easyorders_webhook_log l);

  -- الـ Edge Function بتستخدم البيانات دي عشان تبعت رسالة واتساب للطلب الجديد
  return jsonb_build_object(
    'result',        result,
    'order',         coalesce(saved.order_number, num, eo_id),
    'created',       result = 'created',
    'cancelled',     saved.cancelled_at is not null,
    'customer_name', saved.customer_name,
    'phone',         saved.phone,
    'product',       saved.product);
end $$;

-- ---------- رسايل الواتساب الأوتوماتيك ----------
-- سجل بكل رسالة اتبعتت (أو فشلت) للعميل لما طلب جديد يوصل من EasyOrders
create table if not exists public.whatsapp_log (
  id        bigint generated always as identity primary key,
  sent_at   timestamptz not null default now(),
  order_ref text,
  to_phone  text,
  status    text,
  detail    text
);

-- ---------- الصلاحيات والحماية (Row Level Security) ----------
alter table public.stages        enable row level security;
alter table public.orders        enable row level security;
alter table public.stage_history enable row level security;
alter table public.admins        enable row level security;
alter table public.easyorders_status_map  enable row level security;
alter table public.easyorders_webhook_log enable row level security;
alter table public.whatsapp_log           enable row level security;

-- الصلاحيات اللي الموقع محتاجها بالظبط (شغالة سواء علّمت على
-- "Grant API access to new tables automatically" وانت بتعمل المشروع أو لأ).
-- الـ RLS تحت هي اللي بتحدد مين يشوف إيه.
grant usage on schema public to anon, authenticated;
grant select on public.stages to anon, authenticated;
grant insert, update, delete on public.stages to authenticated;
grant select, insert, update, delete on public.orders to authenticated;
grant select on public.stage_history to authenticated;
grant select on public.admins to authenticated;
grant select, insert, update, delete on public.easyorders_status_map to authenticated;
grant select on public.easyorders_webhook_log to authenticated;
grant select on public.whatsapp_log to authenticated;

-- الزوار (anon) مالهمش أي وصول مباشر للطلبات
revoke all on public.orders, public.stage_history, public.admins,
              public.easyorders_status_map, public.easyorders_webhook_log,
              public.whatsapp_log from anon;

drop policy if exists "everyone can read stages" on public.stages;
create policy "everyone can read stages" on public.stages
  for select to anon, authenticated using (true);

drop policy if exists "admins manage stages" on public.stages;
create policy "admins manage stages" on public.stages
  for all to authenticated using (public.is_admin()) with check (public.is_admin());

drop policy if exists "admins manage orders" on public.orders;
create policy "admins manage orders" on public.orders
  for all to authenticated using (public.is_admin()) with check (public.is_admin());

drop policy if exists "admins read history" on public.stage_history;
create policy "admins read history" on public.stage_history
  for select to authenticated using (public.is_admin());

drop policy if exists "admins manage status map" on public.easyorders_status_map;
create policy "admins manage status map" on public.easyorders_status_map
  for all to authenticated using (public.is_admin()) with check (public.is_admin());

drop policy if exists "admins read webhook log" on public.easyorders_webhook_log;
create policy "admins read webhook log" on public.easyorders_webhook_log
  for select to authenticated using (public.is_admin());

drop policy if exists "admins read whatsapp log" on public.whatsapp_log;
create policy "admins read whatsapp log" on public.whatsapp_log
  for select to authenticated using (public.is_admin());

drop policy if exists "users see own admin row" on public.admins;
create policy "users see own admin row" on public.admins
  for select to authenticated using (user_id = auth.uid());

revoke execute on function public.admin_list_orders(text, text) from public, anon;
revoke execute on function public.admin_order_counts() from public, anon;
grant execute on function public.admin_list_orders(text, text) to authenticated;
grant execute on function public.admin_order_counts() to authenticated;
grant execute on function public.track_order(text) to anon, authenticated;
-- استقبال EasyOrders: الـ Edge Function بس (بتتصل بحساب الداتابيس نفسه)
revoke execute on function public.easyorders_ingest(jsonb) from public, anon, authenticated;
grant execute on function public.is_admin() to anon, authenticated;

-- ============================================================
-- آخر خطوة: خلي حسابك أدمن
-- 1) Authentication ← Users ← Add user ← اكتب إيميلك وباسورد ← فعّل Auto Confirm
-- 2) شغّل السطر ده بعد ما تكتب إيميلك مكان you@example.com:
--
-- insert into public.admins (user_id) select id from auth.users where email = 'you@example.com';
-- ============================================================
