import unittest
from server.scout_niches import classify,terms


class ScoutNicheTest(unittest.TestCase):
    def test_product_type_and_exclusions(self):
        cases=[
            ('Tecnologia','Teclado mecânico RGB','compatible'),
            ('Eletrônicos','Fone de ouvido sem fio','compatible'),
            ('Tecnologia','Tênis com tecnologia de amortecimento','incompatible'),
            ('Tecnologia','Shampoo com tecnologia hidratante','incompatible'),
            ('Tecnologia','Produto com tecnologia exclusiva','uncertain'),
            ('Casa e cozinha','Jogo de panelas antiaderente','compatible'),
            ('Cozinha','Placa decorativa para casa e cozinha','uncertain'),
            ('Beleza','Secador de cabelo profissional','compatible'),
            ('Pets','Shampoo para cães com aloe','compatible'),
            ('Pets','Shampoo tecnologia hidratante','incompatible'),
        ]
        for niche,title,expected in cases:
            with self.subTest(niche=niche,title=title):self.assertEqual(classify(niche,{'name':title}),expected)

    def test_search_terms_are_specific_and_synonyms_share_rules(self):
        self.assertEqual(terms('Tecnologia',['Tecnologia']),terms('Eletrônicos',[]))
        self.assertIn('teclado',terms('Tecnologia',[]))
        self.assertIn('panela cozinha',terms('Casa e cozinha',[]))
        self.assertEqual(terms('Moda',[]),terms('Roupas e calçados',[]))
        self.assertEqual(terms('Beleza',[]),terms('Beleza e cosméticos',[]))
        self.assertEqual(terms('Tecnologia',[]),terms('Eletrônicos e informática',[]))
        self.assertNotIn('Tecnologia',terms('Tecnologia',['Tecnologia']))
