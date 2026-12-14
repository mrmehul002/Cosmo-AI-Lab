
import streamlit as st

st.set_page_config(
    page_title="COSMO AI LAB",
    page_icon="🧪",
    layout="wide"
)

st.title("🧪 COSMO AI LAB")
st.subheader("AI Powered Cosmetic R&D Platform")

st.write(
    "Welcome to your cosmetic research and development laboratory."
)

menu = st.sidebar.selectbox(
    "Select Your Tool",
    [
        "Dashboard",
        "Ingredient Database",
        "Batch Calculator",
        "Formula Builder",
        "SOP Generator",
        "COA Generator",
        "Cosmetic AI Assistant"
    ]
)

if menu == "Dashboard":
    st.header("Welcome to COSMO AI LAB")
    st.info("Your Cosmetic R&D workspace is ready.")

elif menu == "Ingredient Database":
    st.header("Ingredient Database")
    name = st.text_input("Enter ingredient name")
    if name:
        st.write("Ingredient search:", name)

elif menu == "Batch Calculator":
    st.header("Batch Calculator")
    batch = st.number_input("Batch size (KG)", min_value=0.1, value=1.0)
    percentage = st.number_input("Ingredient percentage", min_value=0.0, max_value=100.0, value=5.0)
    st.success(f"Required quantity: {batch * 1000 * percentage / 100:.2f} grams")

elif menu == "Formula Builder":
    st.header("Formula Builder")
    st.write("Create your cosmetic formula drafts here.")

elif menu == "SOP Generator":
    st.header("Manufacturing SOP Generator")
    st.write("Create manufacturing SOP drafts here.")

elif menu == "COA Generator":
    st.header("Certificate of Analysis")
    st.write("Generate your COA drafts here.")

elif menu == "Cosmetic AI Assistant":
    st.header("Cosmetic AI Assistant")
    question = st.text_input("Ask a cosmetic R&D question")
    if question:
        st.write("Your question:", question)
        st.info("AI connection will be added in a later step.")
