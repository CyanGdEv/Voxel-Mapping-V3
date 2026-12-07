# Reviewed brick painting test

The user confirmed all eight similarity Round 2 cards as brick, in addition to eight original cards. The private review manifest qualifies each card by contact-sheet SHA and card number, preserving both rounds independently. This painting test uses the 16 explicit anchors directly; it does not retrain or deploy the incomplete material classifier.

The generated `Alton_Reviewed_Brick_Painting_Test.mcworld` changes 32,768 full ground blocks inside eight original OS paving polygons. Four-connected completion from anchors is inferred, especially in large mixed-material polygons. Original polygon holes and unseeded components remain. The display palette is 40% brick, 30% terracotta, 20% polished granite and 10% acacia, selected deterministically by coordinate. Actual counts are 13,181 brick, 9,749 terracotta, 6,459 polished granite and 3,379 acacia.

Native export and archive readback passed for every edit. A complete native subchunk comparison confirmed all changes belong to the edit mask, no air occupancy changed, every heightmap record is identical, and all other voxels are identical. Roofs, walls, water and terrain geometry are preserved. No client/in-game visual check was performed. The test receipt beside the world records hashes, review scope and audit results.
