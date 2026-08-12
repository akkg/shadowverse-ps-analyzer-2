import itertools
import numpy as np
import pandas as pd
import streamlit as st

# --- ページ基本設定 ---
st.set_page_config(
    page_title="SV PSルール 戦略エンジン",
    page_icon="⚔️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- カスタムデザイン (CSS) ---
st.markdown(
    """
    <style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 800;
        background: linear-gradient(45deg, #38bdf8, #1e40af);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        color: #64748b;
        font-size: 1.0rem;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background-color: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 10px;
        padding: 15px;
    }
    </style>
""",
    unsafe_allow_html=True,
)

# デフォルトの7デッキ定義
DEFAULT_DECKS = [
    "魔手ウィッチ",
    "疾走AFネメシス",
    "ランプドラゴン",
    "連携ロイヤル",
    "破壊ネメシス",
    "テンポ進化エルフ",
    "進化ビショップ",
]

# 画像の相性表を再現したデフォルト勝率データ (%)
DEFAULT_WIN_RATES = np.array(
    [
        [50.0, 40.0, 60.0, 60.0, 60.0, 40.0, 70.0],  # 魔手W
        [60.0, 50.0, 60.0, 50.0, 60.0, 50.0, 40.0],  # 疾走AF
        [40.0, 40.0, 50.0, 40.0, 40.0, 30.0, 70.0],  # ランプD
        [60.0, 50.0, 60.0, 50.0, 40.0, 60.0, 30.0],  # 連携R
        [40.0, 40.0, 60.0, 60.0, 50.0, 40.0, 70.0],  # 破壊N
        [60.0, 50.0, 70.0, 60.0, 60.0, 50.0, 40.0],  # テンポ進化E
        [30.0, 60.0, 30.0, 70.0, 30.0, 60.0, 50.0],  # 進化B
    ]
)


# 210通りの組合せ生成（キャッシュで高速化）
@st.cache_data
def generate_210_allocations(decks):
    allocations = []
    for p1 in itertools.combinations(decks, 3):
        rem1 = [d for d in decks if d not in p1]
        for p2 in itertools.combinations(rem1, 2):
            p3 = tuple(d for d in rem1 if d not in p2)
            allocations.append({"P1": p1, "P2": p2, "P3": p3})
    return allocations


# 割り当て間の評価関数
def evaluate_allocation_matchup(my_alloc, opp_alloc, matrix_df):
    results = {}
    total_expected = 0.0

    for p_key in ["P1", "P2", "P3"]:
        my_decks = my_alloc[p_key]
        opp_decks = opp_alloc[p_key]

        # プレイヤーごとの総当たり平均勝率
        rates = [
            matrix_df.loc[m, o] / 100.0 for m in my_decks for o in opp_decks
        ]
        avg_rate = np.mean(rates)
        results[p_key] = {
            "avg_win_rate": avg_rate,
            "my_decks": my_decks,
            "opp_decks": opp_decks,
        }
        total_expected += avg_rate

    overall_win_rate = total_expected / 3.0
    return overall_win_rate, results


# --- セッション初期化 ---
if "matchup_df" not in st.session_state:
    st.session_state.matchup_df = pd.DataFrame(
        DEFAULT_WIN_RATES, index=DEFAULT_DECKS, columns=DEFAULT_DECKS
    )

allocations = generate_210_allocations(list(st.session_state.matchup_df.index))

# --- ヘッダー表示 ---
st.markdown(
    '<div class="main-header">⚔️ SV PS Rule Strategy Engine</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="sub-header">手入力した相性マトリクスに基づくリーダー分配最適化＆選出戦術プレイブック</div>',
    unsafe_allow_html=True,
)

# --- タブ構成 ---
tab1, tab2, tab3 = st.tabs(
    [
        "📊 1. 相性表 (データ入力)",
        "🎯 2. リーダー分配 (3・2・2最適化)",
        "⚔️ 3. 戦術プレイブック (BATTLE 1-3)",
    ]
)


# ==========================================
# タブ 1: 相性表の編集
# ==========================================
with tab1:
    st.subheader("📊 環境相性マトリクス (%)")
    st.caption(
        "縦軸（自分）対 横軸（相手）の勝率数値 (%) を自由に編集してください。変更は即座に分析に反映されます。"
    )

    edited_df = st.data_editor(
        st.session_state.matchup_df,
        use_container_width=True,
        height=320,
    )
    st.session_state.matchup_df = edited_df

    c1, c2 = st.columns([1, 4])
    with c1:
        if st.button("🔄 初期データに戻す", use_container_width=True):
            st.session_state.matchup_df = pd.DataFrame(
                DEFAULT_WIN_RATES, index=DEFAULT_DECKS, columns=DEFAULT_DECKS
            )
            st.rerun()

    # 個別デッキの単体平均勝率ランキング
    st.divider()
    st.subheader("📈 デッキ単体 平均期待勝率")
    avg_series = edited_df.mean(axis=1).sort_values(ascending=False)

    col_chart, col_data = st.columns([2, 1])
    with col_chart:
        st.bar_chart(avg_series, color="#38bdf8")
    with col_data:
        st.dataframe(
            avg_series.to_frame(name="全対面平均勝率 (%)").style.format(
                "{:.1f}%"
            ),
            use_container_width=True,
        )


# ==========================================
# タブ 2: リーダー分配シミュレーション
# ==========================================
with tab2:
    st.subheader("🎯 相手チーム構成の設定 & 分配最適化")

    # サイドバー的設定エリア
    with st.container(border=True):
        st.write(" **相手チームの割り当て（判明している場合）**")
        sc1, sc2, sc3 = st.columns(3)

        current_decks = list(st.session_state.matchup_df.index)

        with sc1:
            opp_p1 = st.multiselect(
                "相手 P1 (3枠)",
                current_decks,
                default=current_decks[0:3],
                max_selections=3,
            )
        rem_p2 = [d for d in current_decks if d not in opp_p1]
        with sc2:
            opp_p2 = st.multiselect(
                "相手 P2 (2枠)",
                rem_p2,
                default=[d for d in current_decks[3:5] if d in rem_p2],
                max_selections=2,
            )
        rem_p3 = [d for d in rem_p2 if d not in opp_p2]
        with sc3:
            opp_p3 = st.multiselect(
                "相手 P3 (2枠)", rem_p3, default=rem_p3, max_selections=2
            )

    valid_opp = len(opp_p1) == 3 and len(opp_p2) == 2 and len(opp_p3) == 2

    if not valid_opp:
        st.warning(
            "⚠️ 相手の割り当てが「3枠・2枠・2枠（合計7クラス）」になるよう選択してください。"
        )
    else:
        opp_alloc = {
            "P1": tuple(opp_p1),
            "P2": tuple(opp_p2),
            "P3": tuple(opp_p3),
        }

        # 全210通りの探索計算
        results = []
        for my_alloc in allocations:
            score, details = evaluate_allocation_matchup(
                my_alloc, opp_alloc, st.session_state.matchup_df
            )
            results.append((score, my_alloc, details))

        results.sort(key=lambda x: x[0], reverse=True)

        st.subheader("🏆 推奨リーダー分配 TOP 3")

        for rank, (score, alloc, details) in enumerate(results[:3], 1):
            badge = ["🥇 第1位 (推奨)", "🥈 第2位", "🥉 第3位"][rank - 1]

            with st.expander(
                f"{badge} — チーム全体 期待勝率: {score:.1%}",
                expanded=(rank == 1),
            ):
                rc1, rc2, rc3 = st.columns(3)

                with rc1:
                    st.metric(
                        "P1 (3枠持ち)",
                        f"期待値: {details['P1']['avg_win_rate']:.1%}",
                    )
                    for d in alloc["P1"]:
                        st.badge(d)

                with rc2:
                    st.metric(
                        "P2 (2枠持ち)",
                        f"期待値: {details['P2']['avg_win_rate']:.1%}",
                    )
                    for d in alloc["P2"]:
                        st.badge(d)

                with rc3:
                    st.metric(
                        "P3 (2枠持ち)",
                        f"期待値: {details['P3']['avg_win_rate']:.1%}",
                    )
                    for d in alloc["P3"]:
                        st.badge(d)


# ==========================================
# タブ 3: 戦術プレイブック (BATTLE 1-3)
# ==========================================
with tab3:
    st.subheader("⚔️ 対戦順序 & 個別対面プレイブック")

    if not valid_opp:
        st.info("👈 「2. リーダー分配」タブで相手の構成を正しく入力してください。")
    else:
        best_alloc = results[0][1]
        best_details = results[0][2]

        st.success("第1位推奨のリーダー分配に基づいた戦術指示書です。")

        # BATTLE 1, 2, 3 の個別詳細カード
        battles = [
            ("BATTLE 1 (P1 エース対決)", "P1", best_alloc["P1"], opp_p1),
            ("BATTLE 2 (P2 中堅対決)", "P2", best_alloc["P2"], opp_p2),
            ("BATTLE 3 (P3 メタ対決)", "P3", best_alloc["P3"], opp_p3),
        ]

        for b_title, p_key, my_decks, opp_decks in battles:
            with st.container(border=True):
                st.markdown(f"### {b_title}")

                # 対戦マトリクス作成
                sub_matrix = st.session_state.matchup_df.loc[
                    list(my_decks), list(opp_decks)
                ]

                bc1, bc2 = st.columns([1.5, 1])

                with bc1:
                    st.write("**個別対面勝率マトリクス (%)**")
                    st.dataframe(
                        sub_matrix.style.highlight_max(
                            axis=0, color="#1e3a8a"
                        ).format("{:.0f}%"),
                        use_container_width=True,
                    )

                with bc2:
                    st.write("**💡 初手出し・選出推奨**")
                    # 各デッキの平均勝率
                    deck_means = sub_matrix.mean(axis=1)
                    best_lead = deck_means.idxmax()
                    best_lead_rate = deck_means.max()

                    st.info(
                        f"**推奨初手:** 【{best_lead}】\n\n"
                        f"相手の全選択肢に対する平均勝率: **{best_lead_rate:.1f}%**"
                    )

                    # メタ刺し警告
                    min_val = sub_matrix.min().min()
                    if min_val < 40:
                        st.warning(
                            "⚠️ 危険対面あり: 一部40%未満の不利対面が存在します。相手の初手を読んで当て枠を調整してください。"
                        )