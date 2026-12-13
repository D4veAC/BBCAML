"""Correlate existing, date-aligned news scores with subsequent five-session price returns."""
import numpy as np
import pandas as pd
from korelasi_harga import BG, GRID, HERE, INK, MODELS, OUT, RUST, SLATE, TEAL, block_ci, fmt, frame, grid, plt


def lima_sesi(pairs, prices):
    # The row key is the first exchange session strictly AFTER the news date.
    assert prices.index.is_unique and prices.index.is_monotonic_increasing
    calendar = prices.loc[pairs.index.min():pairs.index.max()].index
    assert pairs.index.equals(calendar), 'Missing price sessions; do not shift a news-only calendar'
    d = pairs[['berikut_n', 'berikut_cnbc', 'berikut_lokal']].copy()
    d['sesi_kelima'] = prices.index.to_series().shift(-4)
    d['tutup_sebelumnya'] = prices.close.shift(1)
    d['buka_pertama'] = prices.open
    d['tutup_kelima'] = prices.close.shift(-4)
    d['return_5_cc_pct'] = 100 * (d.tutup_kelima / d.tutup_sebelumnya - 1)
    d['return_5_oc_pct'] = 100 * (d.tutup_kelima / d.buka_pertama - 1)
    return d.loc[d.sesi_kelima.le(calendar[-1])]


def ukur(d, periode):
    for model in MODELS:
        x = d['berikut_' + model]
        for target in ('return_5_cc_pct', 'return_5_oc_pct', 'tutup_kelima'):
            y = d[target]; ok = x.notna() & y.notna()
            a,b = x[ok],y[ok]
            ci = block_ci(x.to_numpy(),y.to_numpy(),block=10) if target!='tutup_kelima' else (None,None)
            yield dict(periode=periode, model=model, target=target, n_awal=int(ok.sum()),
                       n_judul=int(d.loc[ok,'berikut_n'].sum()), pearson_r=a.corr(b),
                       spearman_rho=a.rank().corr(b.rank()), bawah_95=ci[0], atas_95=ci[1])


def gambar(d, stats):
    plt.rcParams.update({'font.family':'DejaVu Sans','axes.labelcolor':SLATE,'savefig.facecolor':BG})
    fig=frame('Sentimen BBCA dan return lima sesi berikutnya',
              'Return dihitung dari penutupan sebelum sesi pertama hingga penutupan sesi kelima setelah tanggal berita.')
    left=fig.add_axes([.078,.228,.40,.432]); grid(left)
    pairs=d[['berikut_cnbc','return_5_cc_pct']].dropna();x,y=pairs.iloc[:,0],pairs.iloc[:,1]
    left.axhline(0,color=SLATE,lw=.8);left.axvline(0,color=GRID,lw=.8)
    left.scatter(x,y,s=22,alpha=.34,color=TEAL,linewidths=0);xx=np.array([x.min(),x.max()]);left.plot(xx,np.polyval(np.polyfit(x,y,1),xx),color=RUST,lw=2)
    left.set(xlim=(-1.04,1.04),xlabel='Skor sentimen sebelum sesi pertama',ylabel='Return harga selama lima sesi (%)');left.set_xticks([-1,-.5,0,.5,1],['-1','-0,5','0','+0,5','+1'])
    left.set_title('Model CNBC | seluruh arsip',loc='left',color=INK,fontweight='bold',fontsize=15,pad=28)
    left.text(0,1.035,f'{len(x)} titik awal; r = {fmt(x.corr(y))}',transform=left.transAxes,color=TEAL,fontweight='bold',fontsize=11)
    right=fig.add_axes([.645,.228,.287,.432]);grid(right);right.grid(False);right.grid(axis='x',color=GRID,lw=.8);right.axvline(0,color=INK,lw=1.2)
    s=stats[stats.target=='return_5_cc_pct'];pos=[3.1,2.3,1.0,.2];labels=[]
    for row,yy in zip(s.itertuples(),pos):
        color=TEAL if row.model=='cnbc' else SLATE;low,high=row.bawah_95,row.atas_95
        right.plot([low,high],[yy,yy],color=color,lw=2);right.scatter(row.pearson_r,yy,color=color,s=45,zorder=3)
        right.text(row.pearson_r,yy+.17,fmt(row.pearson_r),ha='center',fontsize=9,color=color,fontweight='bold')
        labels.append(('CNBC' if row.model=='cnbc' else 'Adaptasi lokal')+' / '+('arsip' if row.periode=='arsip' else 'uji'))
    right.set(xlim=(-.40,.40),ylim=(-.4,3.8),xlabel='Koefisien korelasi (Pearson r)');right.set_yticks(pos,labels); right.set_xticks([-.4,-.2,0,.2,.4],['-0,4','-0,2','0','+0,2','+0,4'])
    right.set_title('Seberapa pasti hasilnya?',loc='left',color=INK,fontweight='bold',fontsize=15,pad=28)
    right.text(0,1.035,'Titik = korelasi; garis = interval 95%',transform=right.transAxes,color=TEAL,fontweight='bold',fontsize=10)
    fig.text(.075,.097,'Arsip: Mei 2022-Desember 2025. Uji: Oktober-Desember 2025. Hanya jendela dengan lima sesi lengkap yang dihitung.',color=SLATE,fontsize=10.1)
    fig.text(.075,.052,'Titik awal bisa berbagi sesi harga. Interval menggunakan bootstrap blok 10 sesi; analisis ini tidak menguji keuntungan trading.',color=SLATE,fontsize=10.1)
    fig.savefig(OUT/'sentimen-vs-return-5-sesi.png',dpi=160);plt.close(fig)


def cek_jendela():
    idx=pd.to_datetime(['2025-01-03','2025-01-06','2025-01-07','2025-01-09','2025-01-10','2025-01-13','2025-01-14'])
    px=pd.DataFrame({'open':[99,102,100,100,100,100,100], 'close':[100,107,99,101,105,110,130]},index=idx)
    # Friday/weekend news enters Monday; a missing Wednesday is not a session.
    pairs=pd.DataFrame({'berikut_n':[2,0,0,0,0],'berikut_cnbc':[.2,np.nan,np.nan,np.nan,np.nan],'berikut_lokal':[.1,np.nan,np.nan,np.nan,np.nan]},index=idx[1:-1]); got=lima_sesi(pairs,px)
    assert got.index.tolist()==[idx[1]] and got.sesi_kelima.iloc[0]==idx[5]
    assert np.isclose(got.return_5_cc_pct.iloc[0],10) and np.isclose(got.return_5_oc_pct.iloc[0],100*(110/102-1))


if __name__=='__main__':
    cek_jendela()
    px=pd.read_csv(HERE.parents[1]/'data/bbca_ohlcv_snapshot.csv',parse_dates=['date'],index_col='date')[['open','close']]
    assert (px>0).all().all(); cohorts={}; records=[]
    for name in ('arsip','uji_lokal'):
        prev=pd.read_csv(OUT/f'pasangan_{name}.csv',parse_dates=['sesi'],index_col='sesi');d=lima_sesi(prev,px)
        cohorts[name]=d;records.extend(ukur(d,name))
    stats=pd.DataFrame(records);stats.to_csv(OUT/'korelasi_5_sesi.csv',index=False,float_format='%.6f')
    arsip=cohorts['arsip'];pairs=arsip.loc[arsip.berikut_n>0].copy();uji=cohorts['uji_lokal'].query('berikut_n > 0')
    pd.testing.assert_frame_equal(pairs.loc[uji.index],uji)
    pairs['masuk_jendela_uji']=pairs.index.isin(uji.index)
    pairs.to_csv(OUT/'pasangan_5_sesi.csv',index_label='sesi_pertama',float_format='%.8f')
    gambar(arsip,stats);print(stats.to_string(index=False,float_format=lambda v:f'{v:.4f}'))
