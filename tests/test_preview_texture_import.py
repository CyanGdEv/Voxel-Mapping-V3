import struct,tempfile,unittest,zipfile
from pathlib import Path
from voxel_mapper.studio.texture_packs import candidates,load_pack

class TextureImportTests(unittest.TestCase):
    def test_palette_alias_and_faces(self):
        self.assertEqual(candidates("brick_block"),{"brick_block":"bricks"})
        self.assertEqual(candidates("oak_log_x")["oak_log_x:top"],"oak_log_top")
        self.assertEqual(candidates("grass_block")["grass_block:bottom"],"dirt")
        self.assertEqual(candidates("../stone"),{})
    def test_local_pack(self):
        # Minimal header fixture; browser still validates image decode.
        data=b"\x89PNG\r\n\x1a\n"+struct.pack(">I",13)+b"IHDR"+struct.pack(">II",16,16)+b"\x08\x06\x00\x00\x00"+b"\0"*4
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"local.jar"
            with zipfile.ZipFile(path,"w") as z:
                z.writestr("assets/minecraft/textures/block/bricks.png",data)
                z.writestr("assets/minecraft/textures/block/grass_block_top.png",data)
            result=load_pack(path,["brick_block","grass_block"])
            self.assertEqual(set(result),{"brick_block","grass_block:top"})
            self.assertTrue(result["brick_block"].startswith("data:image/png;base64,"))
