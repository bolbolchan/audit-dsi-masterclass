// dashboard.js — Logique complémentaire pour le dashboard collectif
// La logique principale est inline dans dashboard.html pour le polling et Chart.js
// Ce fichier peut être étendu pour des fonctionnalités supplémentaires

(function () {
  "use strict";

  // Utilitaire : formater un pourcentage pour l'affichage
  window.formatPercent = function (value) {
    return Math.round(value) + "%";
  };

  // Utilitaire : calculer l'écart avec la moyenne nationale
  window.computeGap = function (roomValue, nationalValue) {
    const gap = Math.round(roomValue - nationalValue);
    return gap >= 0 ? "+" + gap + "%" : gap + "%";
  };
})();
