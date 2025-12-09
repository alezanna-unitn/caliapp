// This is your test publishable API key.
const stripe = Stripe("pk_test_51SbNTGLUTLdzSrISTSOj9El3PCQWL7PQX8fDg9pgN24qoN86x8YSKEquyRS7iRbX7J5Io24kyfVFKwQMtrT39pDW00L2r9DtWP");

initialize();

// Create a Checkout Session
async function initialize() {
  const fetchClientSecret = async () => {
    const response = await fetch("/create-checkout-session", {
      method: "POST",
    });
    const { clientSecret } = await response.json();
    return clientSecret;
  };

  const checkout = await stripe.initEmbeddedCheckout({
    fetchClientSecret,
  });

  // Mount Checkout
  checkout.mount('#checkout');
}