import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
from wordcloud import WordCloud
from fpdf import FPDF
import tempfile
import os
from datetime import datetime

# Page config
st.set_page_config(page_title="PDF Report: Charts & Wordcloud", layout="wide")
st.title("📄 PDF report with charts & wordcloud")

# ----------------------------
# 1) Input: upload or sample
# ----------------------------
st.sidebar.header("Step 1 — Data input")
uploaded_file = st.sidebar.file_uploader("Upload CSV or Excel (optional)", type=["csv", "xlsx"])
use_sample = st.sidebar.checkbox("Use sample data", value=(uploaded_file is None))

if uploaded_file is not None and not use_sample:
    try:
        if uploaded_file.name.lower().endswith(".csv"):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)
    except Exception as e:
        st.error(f"Failed to read uploaded file: {e}")
        st.stop()
else:
    # sample dataframe
    df = pd.DataFrame({
        "Fruit": ["Apples","Bananas","Cherries","Dates","Elderberries"],
        "Count": [30,15,25,10,20],
        "Notes": ["red apple","yellow banana","red cherry","sweet date","berry"]
    })

st.subheader("Data preview")
st.dataframe(df.head())

# ----------------------------
# 2) Let user pick columns
# ----------------------------
cols = df.columns.tolist()
label_col = st.sidebar.selectbox("Label / category column", options=cols, index=0)

# find numeric columns for selecting values
numeric_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
if numeric_cols:
    value_col = st.sidebar.selectbox("Numeric column (for bar/pie)", options=numeric_cols, index=0)
else:
    value_col = None
    st.sidebar.warning("No numeric column detected. The app will use counts per label for charts.")

# text column for wordcloud (optional)
text_options = [None] + cols
default_text_index = 1 if len(cols) > 1 else 0
text_col = st.sidebar.selectbox("Text column for wordcloud (optional)", options=text_options, index=default_text_index)

# prepare labels & values
if value_col:
    labels = df[label_col].astype(str).tolist()
    values = df[value_col].astype(float).tolist()
else:
    counts = df[label_col].value_counts()
    labels = counts.index.astype(str).tolist()
    values = counts.values.tolist()

# show selected settings
st.markdown(f"*Using*: label = {label_col}   •   value = {value_col if value_col else 'count'}   •   wordcloud_text = {text_col}")

# ----------------------------
# 3) Build charts (matplotlib)
# ----------------------------
st.subheader("Visualizations")

def make_bar_chart(labels, values, title=None):
    fig, ax = plt.subplots()
    ax.bar(labels, values)
    ax.set_title(title or "Bar chart")
    ax.set_ylabel("Value")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    return fig

def make_pie_chart(labels, values, title=None):
    fig, ax = plt.subplots()
    ax.pie(values, labels=labels, autopct="%1.1f%%", startangle=90)
    ax.set_title(title or "Pie chart")
    ax.axis("equal")
    plt.tight_layout()
    return fig

def make_wordcloud_figure(df, labels, values, text_col=None):
    # Build text for the wordcloud:
    if text_col and text_col in df.columns:
        text = " ".join(df[text_col].astype(str).tolist())
    else:
        # repeat labels proportionally but cap to avoid enormous strings
        total = max(1, sum(values))
        scale = max(1, int(total / 1000))  # reduce repetition if totals huge
        tokens = []
        for lab, val in zip(labels, values):
            reps = max(1, int(val / scale))
            reps = min(reps, 500)  # hard cap
            tokens.extend([lab] * reps)
        text = " ".join(tokens)

    wc = WordCloud(width=900, height=400, background_color="white").generate(text)
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    plt.tight_layout()
    return fig

# create figures
fig_bar = make_bar_chart(labels, values, title=f"{label_col} vs {value_col if value_col else 'count'}")
fig_pie = make_pie_chart(labels, values, title="Distribution")
fig_wc = make_wordcloud_figure(df, labels, values, text_col=text_col)

# display
st.pyplot(fig_bar)
st.pyplot(fig_pie)
st.pyplot(fig_wc)

# ----------------------------
# 4) PDF generation options
# ----------------------------
st.sidebar.header("Step 2 — PDF options")
report_title = st.sidebar.text_input("Report title", value="Data Report")
report_author = st.sidebar.text_input("Author", value="Streamlit User")
include_summary = st.sidebar.checkbox("Include a summary page", value=True)

# PDF creation function
def create_pdf_bytes(figures, title="Report", author="Author", summary_text=None):
    # Save figures to temporary png files, then add to FPDF
    temp_paths = []
    try:
        for fig in figures:
            tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            fig.savefig(tmp.name, bbox_inches="tight", dpi=150)
            tmp.close()
            temp_paths.append(tmp.name)
            plt.close(fig)

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)

        # cover / metadata page
        pdf.add_page()
        pdf.set_font("Arial", "B", 16)
        pdf.cell(0, 10, title, ln=True, align="C")
        pdf.ln(6)
        pdf.set_font("Arial", size=10)
        pdf.cell(0, 8, f"Author: {author}", ln=True)
        pdf.cell(0, 8, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", ln=True)
        if summary_text:
            pdf.ln(6)
            pdf.set_font("Arial", size=11)
            pdf.multi_cell(0, 6, summary_text)

        # add images each on its own page
        for img_path in temp_paths:
            pdf.add_page()
            # A4 width is 210mm; leaving 10mm margin left/right -> width 190
            pdf.image(img_path, x=10, w=190)

        # get bytes (latin-1 encoding)
        pdf_bytes = pdf.output(dest="S").encode("latin-1")
        return pdf_bytes
    finally:
        # cleanup temporary image files
        for p in temp_paths:
            try:
                os.remove(p)
            except Exception:
                pass

# ----------------------------
# 5) Generate & download
# ----------------------------
if st.button("Generate PDF Report"):
    with st.spinner("Creating PDF..."):
        summary = None
        if include_summary:
            summary = f"This report visualizes {label_col} (values: {value_col if value_col else 'count'}).\nData rows: {len(df)}."
        pdf_bytes = create_pdf_bytes([fig_bar, fig_pie, fig_wc], title=report_title, author=report_author, summary_text=summary)
        st.success("PDF generated — click download below.")
        st.download_button("⬇ Download PDF", pdf_bytes, file_name="report.pdf", mime="application/pdf")
