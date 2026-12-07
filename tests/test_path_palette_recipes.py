import unittest
import numpy as np
from collections import Counter
from voxel_mapper.path_palette_recipes import RECIPES,NATIVE_STATES,recipe_config
from voxel_mapper.path_textures import apply_palette_textures
class ExactRecipeTests(unittest.TestCase):
    def test_user_numbers_and_exact_totals(self):
        self.assertEqual(set(RECIPES),{1,2,3,4})
        for choices in RECIPES.values():self.assertEqual(sum(w for _,w in choices),100)
        self.assertEqual(RECIPES[3],[('gray_concrete',70),('gray_wool',30)])
        self.assertEqual(NATIVE_STATES['brown_mushroom_block']['huge_mushroom_bits'],14)
        self.assertEqual(recipe_config()['labels']['4'],'Stone Paving')
    def test_real_sampler_matches_weights_without_weathering(self):
        shape=(120,120);path=np.ones(shape,bool);barriers=np.zeros(shape,bool);heights=np.zeros(shape)
        for code,choices in RECIPES.items():
            labels=np.full(shape,code)
            result=apply_palette_textures(np.full(shape,'unchanged'),labels,path,heights,barriers,{code:choices})
            counts=Counter(result['blocks'].flat)
            for name,weight in choices:self.assertLess(abs(counts[name]/labels.size-weight/100),.02)
