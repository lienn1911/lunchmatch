# Blind Box Lunch MVP (Working Draft)

## Product definition

A mobile-first PWA for people in Malaysia who want a surprise lunch for themselves or a small group without browsing a long menu. Users enter how many people are eating, a total food budget, and any ingredients to avoid. The app chooses enough food from one restaurant's recorded menu and opens that restaurant's own cart with the selected items and quantities. The group reviews the revealed food and pays on the restaurant's website.

**Core promise to validate:** After a user taps "Surprise me," the correct combination and quantities are already in the restaurant's cart. Opening the restaurant's home page or an empty cart does not meet this promise. The food becomes visible in the restaurant's cart; this is a blind selection experience, not a hidden purchase.

## First release scope

- Integrate **one** Malaysian restaurant that delivers to the tester's actual address. Pickup-only and next-day-only services do not meet the current MVP. Add more cuisines or restaurants only after the first integration works.
- Start with one affordable restaurant, preferably a pizza chain if its cart can be prefilled. Record its **currently orderable pizzas, sizes, sides, deals, prices, variants, and ingredient information** in our database. Our app does not set or charge its own prices.
- Support **1–4 eaters** initially. Estimate portions using an explicit rule per pizza size or combo; this is a planning estimate, not a restaurant guarantee. Choose a combination that fits the entered **total food budget** where possible.
- Support **one test area** and **one tested cart handoff method**.
- Build a mobile website configured as a PWA. Submit a working live link; Android Chrome users can also add it to their home screen.
- Have at least one team member or family member complete a real order and payment on the restaurant's website, receive the food, and report their experience. Keep their feedback and evidence of use.

## User flow

1. On first use, save ingredients to avoid (for example, shrimp). Keep these preferences on the device so the user does not need to re-enter them every day.
2. Ask for location permission or a manual delivery area, **number of eaters**, and total food budget. Optional preferences may include meal type or vegetarian choices. Verify delivery coverage before offering a restaurant.
3. Filter menu items and valid deals, then generate a combination with enough estimated portions and a food subtotal within budget. If no combination fits, show why and let the user adjust the inputs. Do not reveal the exact food before the surprise action.
4. The user taps "Surprise me." The app opens the restaurant's official cart or checkout page **with every selected item and quantity already added**. The group can review, edit, or cancel the order there, see the final total, and pay.
5. Our app does not receive payment. Without an order confirmation from the restaurant, it may report only that the restaurant's site was opened, not that payment or ordering succeeded.

## Ingredient avoidance and order notes

- Exclude meals known to contain an ingredient the user wants to avoid. For example, if the user selects shrimp, exclude meals whose recorded ingredients include shrimp.
- If an item's ingredients are incomplete or uncertain for a selected restriction, exclude it from automatic selection. Do not label any meal "shrimp-free" or make another safety claim.
- If the restaurant's cart supports a customer note, pass the user's request (for example, "No shrimp, please") into that note. Otherwise, show the note for the user to copy into the restaurant's checkout before payment.
- An order note is a request to the restaurant, not confirmation that the meal can be prepared without the ingredient or without cross-contact. Users with food allergies must confirm suitability with the restaurant before paying.

## Technical and interface definitions

- Format: **mobile-first PWA**. A native Android app is not required for the first release.
- Design reference: **390 × 844 px**; support phone widths of roughly **360–430 px**.
- Use a single-column layout with primary actions easy to tap with one hand. On desktop, center the app within a maximum width of about **430 px**.
- Request permission before accessing location; manual area selection must remain available.
- Menus, prices, deals, stock, and delivery areas can change. A restaurant-listed price is only a food-budget estimate; our app does not quote a final total. The restaurant's website is the source of truth for item price, add-ons, tax, delivery fees, availability, and payment.
- Database records should distinguish each item/size/variant, estimated portions, eligible ordering mode, current menu price, source URL, last checked time, ingredients or exclusions, and a tested cart identifier or link. Combination deals also need their required item counts and allowed options.

## Out of scope for the first release

- Integrating five restaurants across Chinese, Western, Japanese, Korean, and Taiwanese cuisines at once.
- Collecting payments, storing card details, or completing the restaurant's payment step on behalf of the user.
- Assuming every restaurant supports a prefilled cart link. Test each integration separately.
- Making an unverified "allergen-free" guarantee or treating an order note as a guarantee.

## First validation milestones

**Milestone 1 (planning-stage gate):** Find an affordable Malaysian restaurant that a team member or family member can test. Verify that an external link opens its official cart with **all intended items, sizes, quantities, and any deal pricing**. A single-item cart test alone does not prove group ordering. If this is unreliable, change restaurants or revise the product promise.

**Milestone 2:** Complete a real low-cost purchase on the restaurant's website, receive the food, and ask the tester whether the experience worked for them, including whether they noticed an unwanted ingredient or discomfort. Record the flow from selection to checkout, what the restaurant actually charged, delivery or pickup, and the tester's feedback. A single comfortable meal is user feedback, not proof that a dish is safe for everyone with an allergy. In the submission demo, distinguish tested behavior from steps handled by the restaurant's site.

## Decisions still needed

- Test city or postcode, search radius, and a restaurant that can actually serve the tester.
- The portion estimates for each shareable dish or set. The first test must use delivery.
- The restaurant's website platform and whether it supports cart links or an authorized integration.
- Which menu items have sufficiently detailed ingredient information for ingredient avoidance, and whether the restaurant's checkout supports order notes.

See [restaurant research](RESTAURANT_RESEARCH.md) for a dated shortlist, a verified NALÉ cart-link proof of concept, and the delivery/pickup limitations that affect the restaurant choice.

## GitHub references and intended uses

These projects may reduce duplicate work. Check each license before copying code. A similar feature does not mean a project can connect to a real restaurant's cart.

| Project | Use in this MVP | Reuse recommendation and limits |
| --- | --- | --- |
| [vite-plugin-pwa](https://github.com/vite-pwa/vite-plugin-pwa) | Generate the web app manifest, install experience, and offline caching foundation for a Vite app. | **Use as a dependency.** The repository lists an MIT license. |
| [Food Roulette](https://github.com/Buraktalhaa/food-roulette) | Study the random restaurant selection flow, animations, and reveal experience. | **Use as inspiration and implement the web version ourselves.** It is an Expo app; its README states MIT. Its maps and backend are not required for the first release. |
| [TasteMatch](https://github.com/1MansiS/tastematch) | Study menu data structures, menu retrieval from web pages/PDFs/images, and preference matching. | **Study the design first.** It lists an MIT license but remains in development. Automated retrieval must not replace manual verification of menu and allergen data in the first release. |
| [Meal Buddy](https://github.com/Adityaparida123/mealbuddy) | Study the order of filtering: exclude allergen conflicts and unavailable or over-budget meals before making a recommendation. | **Study the logic and implement it ourselves.** No clear repository license was found during review, so do not copy its code. Its full AI chat and admin dashboard are beyond MVP scope. |
| [SafeEats](https://github.com/JoeShans21/Safe-Eats-Parsing) | Study how restaurant, meal, price, ingredient, and allergen fields are organized. | **Study the data model and implement it ourselves.** No clear license was found during review. Automated ingredient parsing is not proof of allergy safety. |

**Suggested stack:** React + Vite + vite-plugin-pwa. Manually check and enter about 10 meals. Exclude unavailable items, items above the user's meal-price budget, and items known or not sufficiently documented to meet the user's ingredient exclusions; then select randomly from the remaining items. If none remain, show "No matching meal" and let the user adjust their filters. Build and test the cart handoff for the chosen restaurant. The official [Shopify cart permalink](https://help.shopify.com/en/manual/checkout-settings/cart-permalink) and [WooCommerce add-to-cart URL](https://woocommerce.com/document/quick-guide-to-woocommerce-add-to-cart-urls/) guides are possible starting points, depending on the restaurant's platform.
