
"use strict";

/* =====================================
   SECURESHIP - MOBILE NAVIGATION
===================================== */

const menuToggle = document.getElementById("menuToggle");
const mainNav = document.getElementById("mainNav");

if (menuToggle && mainNav) {
  menuToggle.addEventListener("click", () => {
    const isOpen = mainNav.classList.toggle("open");

    menuToggle.setAttribute("aria-expanded", String(isOpen));
    menuToggle.setAttribute(
      "aria-label",
      isOpen ? "Close navigation" : "Open navigation"
    );
  });

  mainNav.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      mainNav.classList.remove("open");
      menuToggle.setAttribute("aria-expanded", "false");
      menuToggle.setAttribute("aria-label", "Open navigation");
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && mainNav.classList.contains("open")) {
      mainNav.classList.remove("open");
      menuToggle.setAttribute("aria-expanded", "false");
      menuToggle.setAttribute("aria-label", "Open navigation");
      menuToggle.focus();
    }
  });
}

/* =====================================
   SECURESHIP - CONTACT FORM
===================================== */

const contactForm = document.getElementById("contactForm");
const contactSubmit = document.getElementById("contactSubmit");
const formStatus = document.getElementById("formStatus");

if (contactForm && contactSubmit && formStatus) {

  contactForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    // Browser-side validation
    if (!contactForm.checkValidity()) {
      contactForm.reportValidity();
      return;
    }

    const formData = new FormData(contactForm);

    const contactData = {
      name: formData.get("name").trim(),
      email: formData.get("email").trim(),
      subject: formData.get("subject").trim(),
      message: formData.get("message").trim()
    };

    // Prevent empty submissions
    if (
      !contactData.name ||
      !contactData.email ||
      !contactData.subject ||
      !contactData.message
    ) {
      showFormStatus("Please complete all required fields.", "error");
      return;
    }

    // Loading state
    contactSubmit.disabled = true;
    contactSubmit.textContent = "Sending message...";
    formStatus.className = "form-status";
    formStatus.textContent = "";

    try {
      const response = await fetch("/api/contact", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Accept": "application/json"
        },
        body: JSON.stringify(contactData)
      });

      const result = await response.json().catch(() => ({}));

      if (!response.ok) {
        throw new Error(
          result.error || "Unable to submit your message. Please try again."
        );
      }

      showFormStatus(
        result.message ||
        "Thank you! Your message has been received successfully.",
        "success"
      );

      // Clear fields only after successful API response
      contactForm.reset();

    } catch (error) {
      console.error("SecureShip contact form error:", error);

      showFormStatus(
        error.message ||
        "Something went wrong. Please try again later.",
        "error"
      );

    } finally {
      contactSubmit.disabled = false;
      contactSubmit.innerHTML = 'Send message <span>→</span>';
    }
  });

  function showFormStatus(message, type) {
    formStatus.textContent = message;
    formStatus.className = `form-status is-${type}`;
  }
}
