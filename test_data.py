import unittest
from data import clean,splits,CLASSES,SHOTS,canonical
from engine import metrics
import numpy as np
class Tests(unittest.TestCase):
    def test_duplicates(self):
        raw={"train":[{"news":"  Текст  Новости","labels":0},{"news":"текст новости","labels":0},{"news":"Другой","labels":0},{"news":"Конфликт","labels":1}],
             "test":[{"news":"ТЕКСТ НОВОСТИ","labels":0},{"news":"конфликт","labels":2},{"news":"","labels":0}]}
        rows,e,_=clean(raw);self.assertEqual(len(rows["test"]),1);self.assertEqual(len(rows["train"]),1)
        self.assertEqual(e["duplicates_removed"],{"train":2});self.assertEqual(e["cross_split_groups"],1);self.assertEqual(e["conflict_rows"],2)
    def test_nested(self):
        raw={s:[{"news":f"{s} {i} {j}","labels":i} for i in range(11) for j in range(70)] for s in ("train","test")}
        rows,_,_=clean(raw);train,test=splits(rows,42,5)
        for n in SHOTS:self.assertEqual(len(train[n]),11*n)
        self.assertEqual(len(test),55)
        self.assertTrue(set(r["id"] for r in train[8])<set(r["id"] for r in train[64]))
        self.assertTrue(set(r["id"] for r in test).isdisjoint(r["id"] for r in train[64]))
    def test_metrics(self):
        r=metrics(np.arange(11),np.arange(11));self.assertEqual(r["accuracy"],1.0);self.assertEqual(r["f1"],1.0)
if __name__=="__main__":unittest.main()
