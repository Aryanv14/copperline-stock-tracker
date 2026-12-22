"""Line-delimited JSON service shared by the Electron desktop UI."""
import json
import sys
from datetime import datetime
import pandas as pd
import data
import analysis
from companies import TOP_100, COMPANY_SNAPSHOT_DATE

prices, news = {}, {}
def encode_series(series):
    s=series.dropna()
    return [{"date":str(pd.Timestamp(d).date()),"value":float(v)} for d,v in s.items()]

def explain_move(symbol, focus_date=None):
    """Build the same evidence sections Scout shows in the original desktop app."""
    p=prices.get(symbol,pd.Series(dtype=float)).dropna()
    market=prices.get("SPY",pd.Series(dtype=float)).dropna()
    if len(p)<2:
        return [{"heading":"PRICE TRAIL","body":f"I don't have enough recent {symbol} prices to explain a move yet. Try Refresh in a moment."}]
    recent=p.iloc[-min(64,len(p)):]; daily=analysis.returns(recent)
    top,low=daily.idxmax(),daily.idxmin(); peak=p.max(); peak_day=p.idxmax(); last=float(p.iloc[-1])
    one=analysis.period_return(p,21); three=analysis.period_return(p,63); market_three=analysis.period_return(market,63)
    trail=[f"{symbol} closed at ${last:,.2f} on {pd.Timestamp(p.index[-1]).date()}. It moved {analysis._pct(one)} over about one month and {analysis._pct(three)} over about three months.",
           f"The recent high was ${float(peak):,.2f} on {pd.Timestamp(peak_day).date()}; today's close is {analysis._pct(last/float(peak)-1)} from that high.",
           f"Largest up day: {analysis._pct(float(daily.loc[top]))} on {pd.Timestamp(top).date()}. Largest down day: {analysis._pct(float(daily.loc[low]))} on {pd.Timestamp(low).date()}."]
    focused=None
    if focus_date:
        idx=pd.DatetimeIndex(p.index); target=pd.Timestamp(focus_date).tz_localize(None) if pd.Timestamp(focus_date).tzinfo else pd.Timestamp(focus_date)
        if idx.tz is not None: idx=idx.tz_localize(None)
        pos=idx.get_indexer([target],method="nearest")[0]
        if pos>=0:
            focused=pd.Timestamp(idx[pos]); close=float(p.iloc[pos]); before=float(p.iloc[pos-1]) if pos else None
            move="the first available close in this range" if before is None else f"a daily move of {analysis._pct(close/before-1)}"
            trail.insert(0,f"You picked {focused.date()}: {symbol} closed at ${close:,.2f}, {move} versus the previous trading day.")
    clues=[]; ma50=p.rolling(50).mean().iloc[-1]; ma200=p.rolling(200).mean().iloc[-1]
    if pd.notna(ma50) and pd.notna(ma200): clues.append(f"Price is {'above' if last>=ma50 else 'below'} its 50-day average and {'above' if last>=ma200 else 'below'} its 200-day average. Averages describe the trend, not the reason for it.")
    if three is not None and market_three is not None: clues.append(f"Compared with SPY over about three months, {symbol} {'was ahead' if three-market_three>=0 else 'was behind'} by {analysis._pct(three-market_three)}.")
    related=[]
    for item in news.get(symbol,[]):
        try: day=pd.Timestamp(item.get("date")).date()
        except Exception: continue
        moves=[(top,"up"),(low,"down")]
        if focused is not None: moves.insert(0,(focused,"selected"))
        for move_day,direction in moves:
            if abs((day-pd.Timestamp(move_day).date()).days)<=1: related.append((direction,item)); break
    if related:
        headline=["A headline appeared within a day of the selected date or a large recent move:"]
        for direction,item in related[:3]: headline.append(f"• Near {'the selected day' if direction=='selected' else f'the largest move {direction}'}: “{item.get('title','Untitled')}” ({item.get('publisher','Unknown')}, {item.get('date','')}).")
        headline.append("The timing is a clue to explore, not proof the headline caused the move.")
    else: headline=["I couldn't find a headline dated near those largest daily moves in the available feed, so I can't point to a specific event as the cause. The chart and headlines offer clues, but they don't prove why a stock moved."]
    return [{"heading":"PRICE TRAIL","body":"\n".join(trail)},{"heading":"CHART CLUES","body":"\n".join(clues) if clues else "Not enough benchmark history for a comparison yet."},{"heading":"HEADLINES TO CHECK","body":"\n".join(headline)}]

def handle(method, p):
    global prices, news
    if method == "companies": return {"companies":TOP_100,"snapshot":COMPANY_SNAPSHOT_DATE}
    if method == "refresh":
        symbols=p.get("symbols",["NVDA","AMD"])
        prices={s:data.fetch_symbol(s,"2y") for s in dict.fromkeys([*symbols,"SPY"])}
        news={s:data.fetch_news(s) for s in symbols}
        return {"prices":{s:encode_series(v) for s,v in prices.items()},"news":news}
    if method == "symbol":
        s=p["symbol"]; series=data.fetch_symbol(s,"2y"); headlines=data.fetch_news(s)
        prices[s]=series; news[s]=headlines
        return {"symbol":s,"prices":encode_series(series),"news":headlines}
    if method == "scout_context": return explain_move(p["symbol"],p.get("focus_date"))
    if method == "scout":
        s=p["symbol"]; vals=prices.get(s,pd.Series(dtype=float)); market=prices.get("SPY",pd.Series(dtype=float)); q=p.get("question","").casefold()
        if vals.empty: return "Load stock data first, then ask Scout again."
        latest=float(vals.iloc[-1]); ret=analysis.period_return(vals,21)
        if any(x in q for x in ("head to head", "head-to-head", "compare the two", "which stock", "which company")):
            if len(p.get("symbols", [])) == 2:
                a,b=p["symbols"]; pa,pb=prices.get(a,pd.Series(dtype=float)),prices.get(b,pd.Series(dtype=float))
                window=max(1,int(p.get("range_days",max(len(pa),len(pb)))))
                pa,pb=pa.iloc[-window:],pb.iloc[-window:]
                ma,mb=analysis.metrics(pa,prices.get("SPY")),analysis.metrics(pb,prices.get("SPY"))
                common=pa.index.intersection(pb.index); corr=analysis.returns(pa.loc[common]).corr(analysis.returns(pb.loc[common])) if len(common)>2 else None
                leader=a if (ma["return"] or 0) >= (mb["return"] or 0) else b
                lower=a if (ma["volatility"] or 1) <= (mb["volatility"] or 1) else b
                corr_text=f"{corr:.2f}" if corr is not None and pd.notna(corr) else "unavailable"
                better_sharpe=a if (ma["sharpe"] is not None and mb["sharpe"] is not None and ma["sharpe"]>=mb["sharpe"]) else b if ma["sharpe"] is not None and mb["sharpe"] is not None else "unavailable"
                return f"{leader} has the higher historical return, {lower} has lower volatility, {better_sharpe} has the better Sharpe ratio, and daily return correlation is {corr_text}. These are historical comparisons, not predictions."
        if any(x in q for x in ("why", "cause", "happen", "move", "up", "down")):
            focus=p.get("focus_date")
            day=pd.Timestamp(focus) if focus else vals.index[-1]
            if day in vals.index:
                index=vals.index.get_loc(day); close=float(vals.iloc[index]); prior=float(vals.iloc[index-1]) if index else None
                move=(close/prior-1) if prior else None
                nearby=[]
                for item in news.get(s,[]):
                    try:
                        if abs((pd.Timestamp(item.get("date")).date()-day.date()).days)<=1: nearby.append(item)
                    except Exception: pass
                headline=" ".join(f"A nearby headline was ‘{item['title']}’ ({item['publisher']}, {item['date']})." for item in nearby[:3]); move_text=f"{move:+.2%}" if move is not None else "unavailable"
                if not headline: headline="I couldn't find a headline dated near that session in the available feed."
                return f"{s} closed at ${close:,.2f} on {day.date()} with a day move of {move_text}. {headline} Headline timing is a clue to explore, not proof of cause."
            return f"{s} last closed at ${latest:,.2f} on {pd.Timestamp(vals.index[-1]).date()}. Its latest daily move was {daily:+.2%}. Price history and headline timing cannot prove a cause."
        definitions={"beta":"Beta estimates how much a stock moved with the market; around 1 means it tended to move about as much as SPY.","sharpe":"The Sharpe ratio compares returns with volatility using a 4% risk-free rate. It is historical, not predictive.","volatility":"Volatility describes how much daily returns have varied. Larger values mean larger historical daily moves.","drawdown":"Maximum drawdown is the largest peak-to-trough decline in the selected price history.","moving average":"A moving average smooths prices over trading sessions. Copperline shows 50-day and 200-day averages as trend clues.","correlation":"Correlation describes how strongly two sets of returns tended to move together.","spy":"SPY is an ETF designed to follow the S&P 500 and is used as a broad US market comparison.","return":"Return is percentage change between a period's starting and ending prices."}
        for term,definition in definitions.items():
            if term in q: return definition
        if any(x in q for x in ("buy", "sell", "invest", "recommend", "should i")): return f"I can't tell you whether to buy or sell {s}. I can explain historical returns, risk measures and trend clues, but past data cannot predict a future result."
        if any(x in q for x in ("headline", "news", "article", "event")):
            rows=news.get(s,[])
            return "\n".join(f"• {x['title']} — {x['publisher']}, {x['date']}" for x in rows[:4])+"\nHeadline timing cannot prove a cause." if rows else "No recent headlines are available."
        if any(x in q for x in ("drawdown", "peak", "trough", "recover")):
            d=analysis.max_drawdown(vals)
            return f"{s}'s largest peak-to-trough decline was {d['drawdown']:+.2%}, from {pd.Timestamp(d['peak']).date()} to {pd.Timestamp(d['trough']).date()}; it has {'recovered' if d['recovered'] else 'not recovered'} to that peak." if d['drawdown'] is not None else "Drawdown data unavailable."
        if any(x in q for x in ("best day", "worst day", "largest gain", "biggest loss")):
            r=analysis.returns(vals); low=any(x in q for x in ("worst", "loss")); day=r.idxmin() if low else r.idxmax(); return f"The {'worst' if low else 'best'} session was {r.loc[day]:+.2%} on {pd.Timestamp(day).date()}."
        if any(x in q for x in ("trend", "moving average", "50-day", "200-day")):
            m50,m200=vals.rolling(50).mean().iloc[-1],vals.rolling(200).mean().iloc[-1]
            return f"{s} is at ${latest:,.2f}; its 50-day average is ${m50:,.2f} and 200-day average is ${m200:,.2f}. These are trend clues, not signals or causes." if pd.notna(m50) and pd.notna(m200) else "I need 200 trading sessions to compare both moving averages."
        if "risk" in q or "volatil" in q or "beta" in q or "sharpe" in q:
            m=analysis.metrics(vals,market); return f"{s}: annualized volatility {m['volatility'] if m['volatility'] is not None else 'unavailable'}, Sharpe {m['sharpe'] if m['sharpe'] is not None else 'unavailable'}, beta vs SPY {m['beta'] if m['beta'] is not None else 'unavailable'}. Historical measures are not predictions."
        metric=analysis.metrics(vals,market)
        if "risk" in q or "volatile" in q:
            fmt=lambda x:"unavailable" if x is None or pd.isna(x) else f"{x:.2%}"
            num=lambda x:"unavailable" if x is None or pd.isna(x) else f"{x:.2f}"
            return f"{s}'s annualized volatility is {fmt(metric['volatility'])}, Sharpe ratio is {num(metric['sharpe'])}, and beta versus SPY is {num(metric['beta'])}. These historical measures are not predictions."
        if any(x in q for x in ("return", "performance", "market", "month", "week", "year", "ytd")):
            n=5 if "week" in q else 252 if "year" in q else 63 if "three month" in q else 21
            sr=analysis.period_return(vals,min(n,len(vals)-1)); mr=analysis.period_return(market,min(n,len(market)-1)) if len(market)>1 else None
            return f"Over the recent period, {s} returned {sr:+.2%}; SPY returned {mr:+.2%}. This describes price change, not why it happened." if sr is not None else f"Not enough history for {s}."
        return f"{s} last closed at ${latest:,.2f} ({daily:+.2%}) on {pd.Timestamp(vals.index[-1]).date()}. Its one-month return was {ret:+.2%}. Price clues and headline timing cannot prove the cause of a move."
    raise ValueError("Unknown request: "+method)

for line in sys.stdin:
    try:
        request=json.loads(line); result=handle(request["method"],request.get("params",{})); out={"id":request["id"],"result":result}
    except Exception as e: out={"id":request.get("id"),"error":str(e)}
    print(json.dumps(out,default=str),flush=True)
