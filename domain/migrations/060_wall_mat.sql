-- 展墙装裱：墙号 -> 32 个挂位号的配幅单（四段，每段八幅）。
-- 照片 200mm 宽、框窗 203mm 宽，水平余量 3mm 拆成整毫米的 1mm 与 2mm。
CREATE TABLE wall_mat_plans (
    wall_id TEXT PRIMARY KEY CHECK(length(wall_id) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision > 0),
    status TEXT NOT NULL DEFAULT 'issued' CHECK(status IN ('issued','withdrawn')),
    photo_width_mm INTEGER NOT NULL CHECK(photo_width_mm > 0),
    photo_height_mm INTEGER NOT NULL CHECK(photo_height_mm > 0),
    window_width_mm INTEGER NOT NULL CHECK(window_width_mm > 0),
    narrow_mm INTEGER NOT NULL CHECK(narrow_mm >= 0),
    wide_mm INTEGER NOT NULL CHECK(wide_mm > narrow_mm),
    segment_count INTEGER NOT NULL CHECK(segment_count > 0),
    positions_per_segment INTEGER NOT NULL CHECK(positions_per_segment > 0),
    total_positions INTEGER NOT NULL CHECK(total_positions = segment_count * positions_per_segment),
    start_wide_side TEXT NOT NULL CHECK(start_wide_side IN ('left','right')),
    pattern TEXT NOT NULL CHECK(length(pattern) = total_positions),
    flip_count INTEGER NOT NULL CHECK(flip_count >= 0),
    minimum_flips INTEGER NOT NULL CHECK(minimum_flips >= 0),
    left_total_mm INTEGER NOT NULL,
    right_total_mm INTEGER NOT NULL,
    tie_break TEXT NOT NULL CHECK(length(tie_break) BETWEEN 1 AND 200),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 每个挂位号一张配幅行：宽边在哪一侧，左右各裁（留）多少整毫米。
CREATE TABLE wall_mat_lines (
    wall_id TEXT NOT NULL REFERENCES wall_mat_plans(wall_id),
    position_no INTEGER NOT NULL CHECK(position_no BETWEEN 1 AND 10000),
    segment_no INTEGER NOT NULL CHECK(segment_no >= 1),
    wide_side TEXT NOT NULL CHECK(wide_side IN ('left','right')),
    left_cut_mm INTEGER NOT NULL CHECK(left_cut_mm BETWEEN 0 AND 100),
    right_cut_mm INTEGER NOT NULL CHECK(right_cut_mm BETWEEN 0 AND 100),
    flip_before INTEGER NOT NULL DEFAULT 0 CHECK(flip_before IN (0,1)),
    PRIMARY KEY (wall_id, position_no)
);
CREATE INDEX wall_mat_lines_segment_order
    ON wall_mat_lines(wall_id, segment_no, position_no);

-- 晚到的实裁回执：一张回执一行；同一挂位号只允许真的下一次刀。
CREATE TABLE wall_cut_receipts (
    receipt_ref TEXT PRIMARY KEY CHECK(length(receipt_ref) BETWEEN 1 AND 80),
    wall_id TEXT NOT NULL REFERENCES wall_mat_plans(wall_id),
    position_no INTEGER NOT NULL,
    actual_wide_side TEXT NOT NULL CHECK(actual_wide_side IN ('left','right')),
    actual_left_cut_mm INTEGER NOT NULL CHECK(actual_left_cut_mm BETWEEN 0 AND 100),
    actual_right_cut_mm INTEGER NOT NULL CHECK(actual_right_cut_mm BETWEEN 0 AND 100),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (wall_id, position_no),
    FOREIGN KEY (wall_id, position_no)
        REFERENCES wall_mat_lines(wall_id, position_no)
);
CREATE INDEX wall_cut_receipts_wall_position
    ON wall_cut_receipts(wall_id, position_no);
