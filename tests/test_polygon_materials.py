import unittest
from shapely.geometry import Polygon, LineString, mapping
from voxel_mapper.polygon_materials import match_polygon_material_sources, OSM_MATERIALS
from voxel_mapper.os_survey import safe_ngd_next_params

class MaterialEvidenceTests(unittest.TestCase):
    def polygon(self, holes=None):
        return {'geometry':mapping(Polygon([(0,0),(10,0),(10,10),(0,10)],holes)), 'properties':{'TOID':'test'}}

    def source(self, geometry, material='asphalt', **extra):
        return dict(geometry=geometry,material=material,lineage_family='test',**extra)

    def test_holes_and_boundary_do_not_inherit_material(self):
        polygon=self.polygon([[(3,3),(7,3),(7,7),(3,7)]])
        sources=[self.source(LineString([(4,4),(6,6)])),self.source(LineString([(0,0),(0,10)]))]
        self.assertEqual(match_polygon_material_sources([polygon],sources)[0]['matches'],[])

    def test_matching_segment_never_verifies_whole_polygon(self):
        row=match_polygon_material_sources([self.polygon()],[self.source(LineString([(1,1),(9,1)]))])[0]
        self.assertEqual(row['material_candidate'],'asphalt')
        self.assertFalse(row['polygon_material_verified'])
        self.assertFalse(row['matches'][0]['accepted_material_label'])

    def test_mixed_materials_need_review(self):
        sources=[self.source(LineString([(1,1),(9,1)])),self.source(LineString([(1,8),(9,8)]),'boardwalk')]
        row=match_polygon_material_sources([self.polygon()],sources)[0]
        self.assertEqual(row['status'],'mixed_or_conflicting_mapped_materials')
        self.assertIsNone(row['material_candidate'])

    def test_bridge_and_broad_classifications_cannot_assign_material(self):
        for material,extra in [('asphalt',{'bridge':True}),('paving_unspecified',{}),(None,{'surface_constraint':'Made Sealed'})]:
            row=match_polygon_material_sources([self.polygon()],[self.source(LineString([(1,1),(9,1)]),material,**extra)])[0]
            self.assertIsNone(row['material_candidate'])
        self.assertEqual(OSM_MATERIALS['paving_stones'],'paving_unspecified')

    def test_pagination_keeps_credentials_on_expected_endpoint(self):
        endpoint='https://api.os.uk/features/ngd/items'
        self.assertEqual(safe_ngd_next_params(endpoint,endpoint+'?offset=100&key=secret&token=secret'),{'offset':'100'})
        for target in ['https://example.org/features/ngd/items','http://api.os.uk/features/ngd/items','https://api.os.uk/other']:
            with self.assertRaises(ValueError):safe_ngd_next_params(endpoint,target)
