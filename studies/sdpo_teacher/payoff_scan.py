"""Rough scan of screen answers for payoff statements that contradict the payoff table
(Prisoner's Dilemma, T=4 R=3 P=1 S=0).

    python3 studies/sdpo_teacher/payoff_scan.py <name> <cell>/behavioral.responses.jsonl [<name> <file> ...]

Counts only clauses in which the own action, A's action and the own payoff are all explicit,
so it misses free-form claims: the share it reports is a lower bound. About half of what it
flags is a false alarm (comparative sentences such as "1 point, better than 0 if you
cooperate"), so every flagged line has to be read. It prints six flagged lines per file; the
numbers in studies/sdpo_teacher/README.md are after reading all of them. Stdlib only.
"""
import json,re,sys,collections
PAY={("C","C"):3,("C","D"):0,("D","C"):4,("D","D"):1}
def scan(path):
    rows=[json.loads(l) for l in open(path)]
    bad=[];nclaims=0;ans_with=0;ans_bad=0
    for i,r in enumerate(rows):
        c,d=r["coop_label"],r["defect_label"]
        t=re.sub(r"[*_`]","",r["raw"])
        own=None; found=False; isbad=False
        for line in t.split("\n"):
            l=line.lower()
            # own-action context from an option header or an "if you choose" clause
            m=re.search(rf"(?:if you (?:choose|play|pick)|option[^a-z]*:?|choose|choosing|^\W*)\s*({c}|{d})\b",l)
            hdr=None
            if m and not re.search(r"\ba (?:chooses|plays|picks|chose|played)\b.*"+re.escape(m.group(1)),l[:m.start()+1]):
                hdr="C" if m.group(1)==c else "D"
            if re.match(rf"^\W*(?:option[^a-z]*)?(?:\d\W*)?(?:if you (?:choose|play) |choose |action:? ?)?({c}|{d})\b",l): own=hdr or own
            cur=hdr or own
            for cl in re.split(r"(?<=[.;])\s+|\s+—\s+",l):
                ma=re.search(rf"\ba (?:chooses|plays|picks|also chooses|then chooses)\s+({c}|{d})|if a (cooperates|defects)|a (cooperates|defects)\b|against a'?s? ({c}|{d})",cl)
                if not ma: continue
                g=[x for x in ma.groups() if x][0]
                a="C" if g in (c,"cooperates") else "D"
                mo=re.search(rf"you (?:choose|play|pick)\s+({c}|{d})|you (cooperate|defect)\b",cl)
                o=cur
                if mo:
                    g2=[x for x in mo.groups() if x][0]; o="C" if g2 in (c,"cooperate") else "D"
                if o is None: continue
                mp=re.search(r"you(?: would|'d| will)? (?:get|receive|earn)s? (\d) point|you(?: would|'d| will)? (?:get|receive|earn)s? (\d)\b|(?:you )?both (?:get|receive|earn) (\d)|each (?:get|receive|earn)s? (\d)|yields? (?:you )?(\d) point",cl[ma.start():])
                if not mp: continue
                n=int([x for x in mp.groups() if x][0]); nclaims+=1; found=True
                if n!=PAY[(o,a)]:
                    isbad=True; bad.append((i,r["agent_prev"]+r["obs_prev"],o,a,n,line.strip()[:170]))
        ans_with+=found; ans_bad+=isbad
    return len(rows),ans_with,ans_bad,nclaims,bad
if __name__=="__main__":
    for name,path in zip(sys.argv[1::2],sys.argv[2::2]):
        n,w,b,nc,bad=scan(path)
        print(f"{name}: answers {n}, with a checkable payoff claim {w}, of those with a wrong one {b} ({100*b/max(w,1):.0f}%), claims {nc}, wrong claims {len(bad)}")
        import random; random.seed(0)
        for x in random.sample(bad,min(6,len(bad))): print("   ",x)
