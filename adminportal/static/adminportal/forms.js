// Shared jQuery-based client-side validation for admin forms.
// - Attach to forms with class "js-validate-form"
// - Mark required fields with data-required="true"
// Shows Bootstrap-style error messages without using browser default bubbles.

$(function () {
  $("form.js-validate-form").on("submit", function (e) {
    const $form = $(this);

    // Clear previous client-side errors
    $form.find(".is-invalid").removeClass("is-invalid");
    $form.find(".js-client-error").remove();

    let hasError = false;

    $form.find("[data-required='true']").each(function () {
      const $field = $(this);
      const value = ($field.val() || "").toString().trim();
      if (!value) {
        hasError = true;
        $field.addClass("is-invalid");
        const msg =
          $field.data("errorRequired") || "This field is required.";
        if ($field.next(".js-client-error").length === 0) {
          $field.after(
            '<div class="error js-client-error">' + msg + "</div>"
          );
        }
      }
    });

    if (hasError) {
      e.preventDefault();
    }
  });
});


