-- 0037 — Freestyle's Allow 3D switch (TMDEV-272).
--
-- A Freestyle video is drawn by the agent in scenes of its own. With the
-- switch on, a scene may be a 3D one (three.js through @remotion/three); with
-- it off, a 3D scene is refused. A person turns it on at the topic, and only
-- while some renderer's GPU test has passed.
--
--   videos.allow_3d            0 = off (2D only), 1 = the agent may draw in 3D
--   projects.default_allow_3d  what a new Freestyle video filed into the
--                              domain starts with
--   videos.drawn_in_3d         1 once a 3D scene of the video was accepted,
--                              written by the MCP server. Such a video keeps
--                              its 3D scenes if the GPU goes away afterwards,
--                              and it is offered to a GPU renderer first
--
-- No backfill: every existing video and domain gets 0, so nothing that exists
-- starts drawing in 3D.
ALTER TABLE videos ADD COLUMN allow_3d INTEGER NOT NULL DEFAULT 0;
ALTER TABLE videos ADD COLUMN drawn_in_3d INTEGER NOT NULL DEFAULT 0;
ALTER TABLE projects ADD COLUMN default_allow_3d INTEGER NOT NULL DEFAULT 0;
