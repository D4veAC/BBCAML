"""Recompute the retrospective BBCA sentiment/price charts from the two shipped checkpoints."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator

HERE = Path(__file__).resolve().parent
OUT = HERE / 'korelasi'
MODELS = ('cnbc', 'lokal')
TARGETS = (('hari', 'close'), ('hari', 'return_cc_pct'), ('berikut', 'return_cc_pct'), ('berikut', 'return_oc_pct'))


def skor():
    import torch
    from safetensors.torch import load_file
    from prediksi import buka, LABELS
    news = pd.read_csv(HERE/'berita_label.csv').merge(pd.read_csv(HERE/'prediksi_lokal.csv'), on=['id','split_lokal'], validate='one_to_one')
    news = news.loc[~news.split_lokal.isin(['di_luar_cakupan','duplikat'])].reset_index(drop=True)
    torch.set_num_threads(5)
    tok, model = buka(); local = torch.nn.Linear(model.config.hidden_size, 3)
    local.load_state_dict(load_file(str(HERE/'bobot/kepala-lokal.safetensors'))); local.eval()
    order = np.argsort(news.judul.str.len().to_numpy(), kind='stable')
    with torch.inference_mode():
        for start in range(0,len(order),32):
            ix = order[start:start+32]; titles = news.loc[ix,'judul'].tolist()
            h = model.bert(**tok(titles, padding=True, truncation=True, max_length=512, return_tensors='pt')).pooler_output
            for key, head, col in [('cnbc',model.classifier,'model_cnbc'),('lokal',local,'model_adaptasi_lokal')]:
                p = head(h).softmax(-1).numpy(); assert (np.array(LABELS)[p.argmax(1)] == news.loc[ix,col].to_numpy()).all()
                news.loc[ix,key] = (p[:,0]-p[:,2]).astype(float)
    news['tanggal'] = pd.to_datetime(news.tanggal,format='%Y-%m-%d'); assert len(news)==1107 and news[list(MODELS)].notna().all().all()
    return news


def pasangkan(news, harga, awal, akhir):
    # Keep the full exchange calendar for pct_change and strict next-session lookup, then cut the outcomes.
    hari = harga.loc[awal:akhir].copy(); idx = harga.index; t = news.tanggal
    nxt = idx.searchsorted(t,side='right'); assert (nxt<len(idx)).all() and (idx[nxt]>t).all()
    for tag, when in [('hari', t), ('berikut', idx[nxt])]:
        grouped = news.groupby(when); means = grouped[list(MODELS)].mean().add_prefix(tag+'_')
        hari = hari.join(means).join(grouped.size().rename(tag+'_n')); hari[tag+'_n']=hari[tag+'_n'].fillna(0).astype(int)
    return hari


def block_ci(x, y):
    # Paired circular five-session blocks preserve news gaps and short-range dependence in the trading calendar.
    n=len(x); rng=np.random.default_rng(42); vals=[]
    for _ in range(20):
        starts=rng.integers(0,n,(100,(n+4)//5,1)); idx=((starts+np.arange(5))%n).reshape(100,-1)[:,:n]
        a,b=x[idx],y[idx]; valid=np.isfinite(a)&np.isfinite(b); a=np.where(valid,a,np.nan); b=np.where(valid,b,np.nan)
        a-=np.nanmean(a,axis=1,keepdims=True); b-=np.nanmean(b,axis=1,keepdims=True)
        vals.extend(np.nansum(a*b,axis=1)/np.sqrt(np.nansum(a*a,axis=1)*np.nansum(b*b,axis=1)))
    return np.quantile(vals,[.025,.975])


def ringkas(data, periode):
    rows=[]
    for tag,metric in TARGETS:
        for name in MODELS:
            x,y=data[tag+'_'+name],data[metric]; ok=x.notna()&y.notna(); a,b=x[ok],y[ok]
            ci=block_ci(x.to_numpy(),y.to_numpy()) if metric!='close' else (None,None)
            rows.append(dict(periode=periode,penyelarasan=tag,target=metric,model=name,sesi=int(ok.sum()),judul=int(data.loc[ok,tag+'_n'].sum()),pearson_r=a.corr(b),spearman_rho=a.rank().corr(b.rank()),batas_95_bawah=ci[0],batas_95_atas=ci[1]))
    return rows

INK='#15323B'; TEAL='#0A716D'; LIGHT='#C6DCD9'; SLATE='#48616C'; RUST='#AD5136'; GRID='#DCE5E3'; BG='#FDFCF8'
fmt=lambda v: f'{v:+.3f}'.replace('-', '\N{MINUS SIGN}').replace('.',',')
def frame(title,subtitle):
    fig=plt.figure(figsize=(12.8,7.2),facecolor=BG);fig.text(.074,.945,'RISET SENTIMEN  /  BBCA',color=TEAL,fontsize=11,fontweight='bold');fig.text(.074,.865,title,color=INK,fontsize=25,fontweight='bold');fig.text(.075,.812,subtitle,color=SLATE,fontsize=12.4);return fig

def grid(ax):
    ax.set_facecolor(BG);ax.set_axisbelow(True);ax.grid(axis='y',color=GRID,linewidth=.8);ax.tick_params(labelsize=10,colors=SLATE,length=0,pad=7)
    for s in ax.spines.values():s.set_visible(False)

def gambar(news, hari):
    plt.rcParams.update({'font.family':'DejaVu Sans','axes.labelcolor':SLATE,'axes.edgecolor':GRID,'savefig.facecolor':BG})
    r=hari.hari_cnbc.corr(hari.close); n=int(hari.hari_cnbc.notna().sum())
    fig=frame('Harga dan sentimen berita BBCA',f'Model CNBC setelah fine-tuning. Pada {n} sesi dengan berita, korelasi skor harian dengan harga tutup: r = {fmt(r)}.')
    top=fig.add_axes([.083,.462,.873,.275]); bot=fig.add_axes([.083,.157,.873,.205],sharex=top)
    for ax in (top,bot):grid(ax)
    top.plot(hari.index,hari.close,color=INK,lw=1.65);top.set_title('Harga penutupan per sesi (Rp)',loc='left',fontsize=12,color=INK,fontweight='bold',pad=7);top.tick_params(labelbottom=False);top.yaxis.set_major_locator(MaxNLocator(4,integer=True));top.yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v:,.0f}'.replace(',','.')))
    week=news.groupby(news.tanggal.dt.to_period('W-SUN')).cnbc.mean(); centers=week.index.start_time+pd.Timedelta(days=2);bot.bar(centers,week.values,width=5.4,color=np.where(week.values>=0,TEAL,RUST),linewidth=0);bot.axhline(0,color=SLATE,lw=.8);bot.set(ylim=(-1.04,1.04),yticks=[-1,0,1]);bot.set_title('Sentimen rata-rata per pekan  (−1 negatif, +1 positif)',loc='left',fontsize=12,color=INK,fontweight='bold',pad=8)
    ticks=[t for t in pd.date_range(news.tanggal.min(),news.tanggal.max(),freq='MS') if t.month in (1,7)]+[news.tanggal.max()]; bulan=['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Agu','Sep','Okt','Nov','Des']; bot.set_xticks(ticks,labels=[f'{bulan[t.month-1]} {t.year}' for t in ticks]);bot.set_xlim(news.tanggal.min()-pd.Timedelta(days=3),news.tanggal.max()+pd.Timedelta(days=4))
    fig.text(.075,.056,'Batang hanya untuk pekan dengan berita. Korelasi dihitung per sesi, bukan dari batang mingguan.',color=SLATE,fontsize=10.1)
    fig.savefig(OUT/'harga-vs-sentimen.png',dpi=160);plt.close(fig)
    fig=frame('Sentimen lebih terkait dengan hari berita terbit','Perubahan harga adalah return dari penutupan sebelumnya ke penutupan sesi yang ditampilkan. Satu titik = satu sesi.')
    chart=[('hari','Hari berita terbit'),('berikut','Sesi pertama setelah tanggal berita')]
    for i,(tag,label) in enumerate(chart):
        ax=fig.add_axes([.078+.486*i,.213,.394,.448]);grid(ax);z=hari[[tag+'_cnbc','return_cc_pct']].dropna();x,y=z.iloc[:,0],z.iloc[:,1]
        ax.axvline(0,color=GRID,lw=1);ax.axhline(0,color=SLATE,lw=.75);ax.scatter(x,y,s=20,color=TEAL,alpha=.32,edgecolor='none'); slope,intercept=np.polyfit(x,y,1);xx=np.array([x.min(),x.max()]);ax.plot(xx,intercept+slope*xx,color=RUST,lw=2.1)
        ax.set_title(label,loc='left',pad=27,fontsize=14,color=INK,fontweight='bold');ax.text(0,1.025,f'r = {fmt(x.corr(y))}   /   {len(z)} sesi',transform=ax.transAxes,color=TEAL,fontsize=11,fontweight='bold');ax.set(xlim=(-1.04,1.04),xticks=[-1,-.5,0,.5,1]);ax.set_xticklabels(['−1','−0,5','0','+0,5','+1']);ax.set_xlabel('Skor sentimen',fontsize=11,labelpad=8)
        if not i: ax.set_ylabel('Return BBCA (%)',fontsize=11,labelpad=5)
        lim=int(np.ceil(hari.loc[hari[['hari_cnbc','berikut_cnbc']].notna().any(axis=1),'return_cc_pct'].abs().max()/2)*2);ax.set_ylim(-lim,lim);ax.yaxis.set_major_locator(MaxNLocator(6,integer=True))
    fig.text(.075,.084,'Garis jingga = tren linear. Judul akhir pekan atau libur masuk ke sesi berikutnya; hari tanpa berita dibiarkan kosong.',color=SLATE,fontsize=10)
    fig.text(.075,.044,'Sumber: arsip berita BBCA dan harga OHLCV proyek, Mei 2022–Desember 2025. Waktu terbit intrahari tidak tersedia.',color=SLATE,fontsize=10)
    fig.savefig(OUT/'sentimen-vs-return.png',dpi=160);plt.close(fig)


def cek_tanggal():
    harga=pd.DataFrame({'close':[10,11,12,13]},index=pd.to_datetime(['2025-01-03','2025-01-06','2025-01-07','2025-01-08']))
    data=pd.DataFrame({'tanggal':pd.to_datetime(['2025-01-03','2025-01-04','2025-01-05','2025-01-07']),'cnbc':[-1,1,1,-1],'lokal':[-1,1,1,-1]})
    d=pasangkan(data,harga,'2025-01-03','2025-01-07')
    assert d.hari_n.tolist()==[1,0,1] and d.berikut_n.tolist()==[0,3,0]
    assert pd.isna(d.hari_cnbc.iloc[1]) and np.isclose(d.berikut_cnbc.iloc[1],1/3)


def main():
    cek_tanggal()
    news=skor(); harga=pd.read_csv(HERE.parents[1]/'data/bbca_ohlcv_snapshot.csv',parse_dates=['date'],index_col='date')[['open','close']]
    assert harga.index.is_unique and harga.index.is_monotonic_increasing and (harga>0).all().all()
    harga['return_cc_pct']=100*harga.close.pct_change();harga['return_oc_pct']=100*(harga.close/harga.open-1)
    OUT.mkdir(exist_ok=True); rows=[]; dateset=news.tanggal.max()
    for name,sub in [('arsip',news),('uji_lokal',news[news.split_lokal=='uji'])]:
        pairs=pasangkan(sub,harga,sub.tanggal.min(),dateset);rows+=ringkas(pairs,name)
        pairs.to_csv(OUT/f'pasangan_{name}.csv',index_label='sesi',float_format='%.8f')
        if name=='arsip':gambar(news,pairs)
    pd.DataFrame(rows).to_csv(OUT/'korelasi.csv',index=False,float_format='%.6f');print(pd.DataFrame(rows).to_string(index=False,float_format=lambda x:f'{x:.4f}'))

if __name__=='__main__': main()
