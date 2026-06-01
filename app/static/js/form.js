// form.js — Logique de soumission du formulaire d'audit DSI

window.submitAudit = async function (payload) {
  const submitBtn = document.getElementById("submit-btn");
  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Envoi en cours...";
  }

  try {
    const response = await fetch("/api/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.detail || `Erreur ${response.status}`);
    }

    const data = await response.json();
    return data;
  } catch (error) {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Soumettre mon audit";
    }
    alert("Erreur lors de l'envoi : " + error.message);
    throw error;
  }
};
