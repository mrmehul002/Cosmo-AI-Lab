
import streamlit as st
from huggingface_hub import InferenceClient
import pandas as pd

st.set_page_config(
    page_title="COSMO AI LAB",
    page_icon="🧪",
    layout="wide"
)

st.title("🧪 COSMO AI LAB")
st.caption("Cosmetic Research & Development Assistant")

# ---------------- SIDEBAR ----------------

menu = st.sidebar.radio(
    "Select Module",
    [
        "Dashboard",
        "AI Assistant",
        "Ingredient Database",
        "Batch Calculator",
        "Formula Builder",
        "SOP Generator",
        "COA Generator"
    ]
)

# ---------------- INGREDIENT DATABASE ----------------

if "ingredients" not in st.session_state:
    st.session_state.ingredients = [
        {"Name": "Glycerin", "Function": "Humectant"},
        {"Name": "Carbopol 940", "Function": "Thickener"},
        {"Name": "BTMS-50", "Function": "Conditioning emulsifier"},
        {"Name": "CAPB", "Function": "Surfactant"},
        {"Name": "Panthenol", "Function": "Conditioning agent"},
        {"Name": "EDTA", "Function": "Chelating agent"}
    ]

# ---------------- DASHBOARD ----------------

if menu == "Dashboard":
    st.header("Welcome to COSMO AI LAB")

    c1, c2, c3 = st.columns(3)
    c1.metric("Ingredients", len(st.session_state.ingredients))
    c2.metric("Modules", "6")
    c3.metric("AI Assistant", "Available")

    st.divider()
    st.subheader("Your Cosmetic R&D Workspace")
    st.write("""
    - AI Cosmetic Formulation Assistant
    - Raw Material Knowledge Base
    - Batch Size Calculator
    - Formula Builder
    - SOP Generator
    - COA Generator
    """)

# ---------------- AI ASSISTANT ----------------

elif menu == "AI Assistant":
    st.header("🤖 Cosmetic AI Assistant")

    MODEL = MODEL = "Qwen/Qwen3-30B-A3B"

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for message in st.session_state.chat_history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input(
        "Ask your cosmetic formulation question..."
    )

    if question:
        st.session_state.chat_history.append(
            {"role": "user", "content": question}
        )

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            try:
                token = st.secrets.get("HF_TOKEN", "")

                if not token:
                    st.error("HF_TOKEN not found in Streamlit Secrets.")

                else:
                    client = InferenceClient(
                        model=MODEL,
                        token=token
                    )

                    messages = [
                        {
                            "role": "system",
                            "content": (
                                "You are COSMO AI LAB, a cosmetic R&D "
                                "assistant. Help with cosmetic ingredients, "
                                "formulation science, percentages, pH, "
                                "manufacturing procedures and quality control. "
                                "Ask for missing details when necessary. "
                                "Never invent supplier specifications or "
                                "claim a formula is safety or stability tested. "
                                "Clearly explain that proposed formulas need "
                                "laboratory trials, preservation testing, "
                                "stability testing, compatibility testing "
                                "and regulatory review before commercial use. "
                                "Answer clearly and practically."
                            )
                        }
                    ]

                    for item in st.session_state.chat_history[-10:]:
                        messages.append(item)

                    response = client.chat_completion(
                        messages=messages,
                        max_tokens=600,
                        temperature=0.3
                    )

                    answer = response.choices[0].message.content

                    st.markdown(answer)

                    st.session_state.chat_history.append(
                        {"role": "assistant", "content": answer}
                    )

            except Exception as e:
                st.error("AI connection error. Please check your token, "
                         "model availability and Hugging Face permissions.")
                st.code(str(e))

    if st.button("Clear Chat"):
        st.session_state.chat_history = []
        st.rerun()

# ---------------- INGREDIENT DATABASE ----------------

elif menu == "Ingredient Database":
    st.header("🧴 Ingredient Database")

    search = st.text_input("Search ingredient")

    filtered = [
        item for item in st.session_state.ingredients
        if search.lower() in item["Name"].lower()
    ]

    if filtered:
        st.dataframe(
            pd.DataFrame(filtered),
            use_container_width=True
        )
    else:
        st.info("No ingredient found.")

    st.divider()
    st.subheader("Add New Ingredient")

    name = st.text_input("Ingredient Name")
    function = st.text_input("Ingredient Function")

    if st.button("Add Ingredient"):
        if name.strip():
            st.session_state.ingredients.append(
                {"Name": name.strip(), "Function": function.strip()}
            )
            st.success("Ingredient added.")
            st.rerun()
        else:
            st.warning("Please enter ingredient name.")

# ---------------- BATCH CALCULATOR ----------------

elif menu == "Batch Calculator":
    st.header("⚖️ Batch Calculator")

    batch = st.number_input(
        "Batch Size (kg)",
        min_value=0.1,
        value=1.0,
        step=0.5
    )

    ingredient = st.text_input("Ingredient Name")
    percentage = st.number_input(
        "Percentage (%)",
        min_value=0.0,
        max_value=100.0,
        value=1.0
    )

    if st.button("Calculate Quantity"):
        quantity = batch * percentage / 100
        st.success(f"{ingredient}: {quantity:.4f} kg")
        st.write(f"Quantity in grams: {quantity * 1000:.2f} g")

# ---------------- FORMULA BUILDER ----------------

elif menu == "Formula Builder":
    st.header("🧪 Formula Builder")

    product = st.text_input("Product Name")
    batch = st.number_input(
        "Batch Size (kg)",
        min_value=0.1,
        value=1.0
    )

    st.write("Enter one ingredient per line.")
    st.caption("Format: Ingredient Name, Percentage")

    formula = st.text_area(
        "Formula",
        value="Water, 90\nGlycerin, 5\nPanthenol, 1\nOther, 4",
        height=180
    )

    if st.button("Calculate Formula"):
        rows = []
        total = 0

        try:
            for line in formula.strip().splitlines():
                name, percent = line.rsplit(",", 1)
                percent = float(percent.strip())
                quantity = batch * percent / 100
                total += percent

                rows.append({
                    "Ingredient": name.strip(),
                    "Percentage": percent,
                    "Quantity (kg)": round(quantity, 4),
                    "Quantity (g)": round(quantity * 1000, 2)
                })

            st.dataframe(
                pd.DataFrame(rows),
                use_container_width=True
            )

            st.write(f"Total Formula: {total:.2f}%")

            if abs(total - 100) < 0.001:
                st.success("Formula total is 100%.")
            else:
                st.warning("Formula total must equal 100%.")

        except Exception:
            st.error(
                "Invalid format. Example: Glycerin, 5"
            )

# ---------------- SOP GENERATOR ----------------

elif menu == "SOP Generator":
    st.header("📋 SOP Generator")

    product = st.text_input("Product Name")
    phase = st.text_area("Phases and Ingredients")
    temperature = st.text_input("Processing Temperature")
    ph = st.text_input("Target pH")
    steps = st.text_area("Manufacturing Steps")

    if st.button("Generate SOP"):
        sop = f"""
        COSMO AI LAB - SOP

        Product: {product}

        Phases and Ingredients:
        {phase}

        Processing Temperature:
        {temperature}

        Target pH:
        {ph}

        Manufacturing Steps:
        {steps}

        Note: Verify the SOP through laboratory trials
        and approved manufacturing procedures.
        """

        st.text_area("Generated SOP", sop, height=300)
        st.download_button(
            "Download SOP",
            sop,
            file_name="cosmo_sop.txt"
        )

# ---------------- COA GENERATOR ----------------

elif menu == "COA Generator":
    st.header("📄 COA Generator")

    product = st.text_input("Product Name")
    batch = st.text_input("Batch Number")
    colour = st.text_input("Colour")
    appearance = st.text_input("Appearance")
    ph = st.text_input("pH")
    viscosity = st.text_input("Viscosity")
    remarks = st.text_input("Remarks")

    if st.button("Generate COA"):
        coa = f"""
        CERTIFICATE OF ANALYSIS

        Company: COSMO AI LAB
        Product: {product}
        Batch Number: {batch}

        Colour: {colour}
        Appearance: {appearance}
        pH: {ph}
        Viscosity: {viscosity}
        Remarks: {remarks}

        Prepared for review and approval.
        """

        st.text_area("COA Preview", coa, height=300)

        st.download_button(
            "Download COA",
            coa,
            file_name="cosmo_coa.txt"
        )

# ---------------- FOOTER ----------------

st.sidebar.divider()
st.sidebar.caption("COSMO AI LAB | Cosmetic R&D Platform")
st.sidebar.caption("Prototype version 1.0")
    
