"""Armazenamento central. Ordena pelo tempo da origem, nunca pela ordem de chegada, e descarta duplicatas."""
import bisect


class Historiador:
    def __init__(self):
        self.series, self.chaves, self.duplicadas, self.fora_de_ordem = {}, set(), 0, 0
        self.duplicadas_por_tag = {}

    def gravar(self, a):
        chave = (a.tag, a.ts_utc)
        if chave in self.chaves:
            self.duplicadas += 1
            self.duplicadas_por_tag[a.tag] = self.duplicadas_por_tag.get(a.tag, 0) + 1
            return False
        self.chaves.add(chave)
        s = self.series.setdefault(a.tag, [])
        if s and a.ts_utc < s[-1].ts_utc:
            self.fora_de_ordem += 1
        bisect.insort(s, a, key=lambda x: x.ts_utc)
        return True

    def serie(self, tag):
        return self.series.get(tag, [])
