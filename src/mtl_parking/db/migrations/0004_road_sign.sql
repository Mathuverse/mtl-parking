-- Signalisation routière (excluant le stationnement): road signs, same columns as staging.sign.
-- Loaded because many parking sub-plates (seasons, towing zones, permit exemptions) are filed
-- in this dataset rather than in the parking one (docs/data-gaps.md).
CREATE TABLE staging.road_sign (LIKE staging.sign INCLUDING ALL);

-- Which staging table a served sign came from.
ALTER TABLE serving.sign ADD COLUMN source text NOT NULL DEFAULT 'sign';
