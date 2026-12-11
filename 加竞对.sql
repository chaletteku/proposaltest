-- ============================================================
-- 加竞对专用。只跑这一段,永远不要重跑 schema.sql 的整段。
-- 账号名:纯账号名,不要 @,不要链接。重复跑不会报错。
-- ============================================================
insert into competitors (username, tracker, active) values
  ('新竞对1', 'IG', true),
  ('新竞对2', 'IG', true),
  ('新竞对3', 'IG', true)
on conflict do nothing;

-- Facebook 专页竞对:tracker 填 'FB',贴专页链接或专页名字都可以
-- insert into competitors (username, tracker, active) values
--   ('https://www.facebook.com/新FB专页', 'FB', true)
-- on conflict do nothing;

-- TikTok 竞对:tracker 填 'TT',贴账号名或主页链接都可以(不要贴视频链接)
-- insert into competitors (username, tracker, active) values
--   ('https://www.tiktok.com/@新TikTok账号', 'TT', true)
-- on conflict do nothing;

-- 第一次加 TikTok、而且数据库是以前建的?先跑这一句,才存得到播放数:
-- alter table posts add column if not exists views bigint, add column if not exists shares integer, add column if not exists saves integer;

-- 想停掉某个竞对(保留数据,只是不再抓):
-- update competitors set active = false where lower(username) = lower('要停的账号名');

-- 看现在在追踪哪些:
-- select username, tracker, active, notes from competitors order by active desc, username;
