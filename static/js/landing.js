(() => {
  const festiveGreeting = document.getElementById("festive-greeting");

  if (festiveGreeting) {
    const closeButton = festiveGreeting.querySelector(".festive-greeting__close");
    const heroImage = festiveGreeting.querySelector(".festive-greeting__art");
    heroImage?.addEventListener("error", () => {
      if (heroImage.dataset.fallbackApplied === "true") {
        return;
      }

      heroImage.dataset.fallbackApplied = "true";
      heroImage.src = "/static/images/sankranthi-greeting.svg";
    });
    const formatLocalDate = (date) => [
      date.getFullYear(),
      String(date.getMonth() + 1).padStart(2, "0"),
      String(date.getDate()).padStart(2, "0"),
    ].join("-");
    const today = formatLocalDate(new Date());
    const startDate = festiveGreeting.dataset.startDate;
    const endDate = festiveGreeting.dataset.endDate;
    const durationMs = Number(festiveGreeting.dataset.durationMs) || 5000;
    const closeAnimationMs = window.matchMedia("(prefers-reduced-motion: reduce)").matches
      ? 0
      : 360;

    if (startDate && endDate && today >= startDate && today <= endDate) {
      let dismissTimer;

      const dismissGreeting = () => {
        if (festiveGreeting.hidden || festiveGreeting.classList.contains("is-closing")) {
          return;
        }

        window.clearTimeout(dismissTimer);
        festiveGreeting.classList.add("is-closing");
        window.setTimeout(() => {
          if (festiveGreeting.contains(document.activeElement)) {
            closeButton?.blur();
          }
          festiveGreeting.setAttribute("aria-hidden", "true");
          festiveGreeting.hidden = true;
          festiveGreeting.classList.remove("is-visible", "is-closing");
        }, closeAnimationMs);
      };

      festiveGreeting.hidden = false;
      festiveGreeting.setAttribute("aria-hidden", "false");
      window.requestAnimationFrame(() => {
        festiveGreeting.classList.add("is-visible");
      });

      dismissTimer = window.setTimeout(dismissGreeting, durationMs);
      closeButton?.addEventListener("click", dismissGreeting);
    }
  }

  const themeToggle = document.getElementById("theme-toggle");
  if (themeToggle) {
    const savedTheme = window.localStorage.getItem("uh-theme")
      || window.localStorage.getItem("bizflow-landing-theme")
      || "dark";
    const applyTheme = (theme) => {
      const currentTheme = theme === "light" ? "light" : "dark";
      document.documentElement.dataset.theme = currentTheme;
      document.body.dataset.theme = currentTheme;
      themeToggle.setAttribute("aria-pressed", String(currentTheme === "light"));
      themeToggle.setAttribute(
        "aria-label",
        `Switch to ${currentTheme === "dark" ? "light" : "dark"} theme`,
      );
      themeToggle.title = `Switch to ${currentTheme === "dark" ? "light" : "dark"} theme`;
    };

    applyTheme(savedTheme);
    window.localStorage.setItem("uh-theme", document.documentElement.dataset.theme);
    themeToggle.addEventListener("click", () => {
      const nextTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      applyTheme(nextTheme);
      window.localStorage.setItem("uh-theme", nextTheme);
      window.localStorage.setItem("bizflow-landing-theme", nextTheme);
    });
    window.addEventListener("storage", (event) => {
      if (event.key === "uh-theme" || event.key === null) {
        applyTheme(event.newValue === "light" ? "light" : "dark");
      }
    });
  }

  const navigationToggle = document.querySelector(".nav-toggle");
  const navigation = document.getElementById("primary-navigation");

  if (navigationToggle && navigation) {
    const closeNavigation = () => {
      navigation.classList.remove("is-open");
      navigationToggle.setAttribute("aria-expanded", "false");
      navigationToggle.setAttribute("aria-label", "Open navigation");
    };

    navigationToggle.addEventListener("click", () => {
      const isOpen = navigationToggle.getAttribute("aria-expanded") === "true";
      navigation.classList.toggle("is-open", !isOpen);
      navigationToggle.setAttribute("aria-expanded", String(!isOpen));
      navigationToggle.setAttribute(
        "aria-label",
        isOpen ? "Open navigation" : "Close navigation",
      );
    });

    navigation.addEventListener("click", (event) => {
      if (event.target instanceof Element && event.target.closest("a")) {
        closeNavigation();
      }
    });

    document.addEventListener("keydown", (event) => {
      if (
        event.key === "Escape" &&
        navigationToggle.getAttribute("aria-expanded") === "true"
      ) {
        closeNavigation();
        navigationToggle.focus();
      }
    });

    window.addEventListener("resize", () => {
      if (window.innerWidth > 900) {
        closeNavigation();
      }
    });
  }
})();
