-- للاختبارات: بيقلّد اختيار "Grant API access to new tables automatically" وهو متعلّم
alter default privileges in schema public grant all on tables to anon, authenticated;
alter default privileges in schema public grant all on sequences to anon, authenticated;
alter default privileges in schema public grant execute on functions to anon, authenticated;
