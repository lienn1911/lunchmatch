# Malaysian restaurant research for Blind Box Lunch

Checked on 1 December 2026. This is a shortlist for the **one-restaurant MVP**, not a claim that every site is integrated. The tester's exact location has not been selected, so delivery coverage remains to be checked against their address. Prices and availability may change.

**Latest status:** TAPAULAH is **not validated for ordering**. The user reported its Add to Cart action failed. In my browser, the selected Wet World outlet showed a listed RM14.50 rice meal as “Sold Out!” in its item popup; pressing Add to Cart did not put it in the cart. This observation does not prove every outlet or item is broken, but it is enough to remove TAPAULAH from the MVP shortlist until a real available meal can be added and checked out for delivery. Restoran Maju Ahmad is also excluded because its site is in maintenance mode.

## Budget-first correction

The earlier NALÉ recommendation was technically promising but too expensive and inconvenient for an everyday student lunch. The team's preferred examples are ordinary chains such as Sushi King, Domino's, Pizza Hut, and Subway. **None of these four yet has a verified external link that prefills its cart**, so low price and technical feasibility must be checked separately.

| Chain | Verified affordability and ordering evidence | Cart-link finding | MVP verdict |
| --- | --- | --- | --- |
| [Domino's Malaysia](https://www.dominos.com.my/menu-onlinedeals) | Official online deals list a personal pizza **from RM7.95**. The site takes online orders; final cost depends on store, options, and delivery/pickup. | No working external add-to-cart link verified. Store and deal selections may be session dependent. | **First chain to investigate**: cheapest verified single-meal offer in this group. Do a browser cart test before promising direct checkout. |
| [Pizza Hut Malaysia](https://www.pizzahut.com.my/products) | Official site has online delivery/pickup, personal combos, rice, pasta, and other single-person choices. It requires a store/location for accurate prices. Its site lists a process fee in the [terms](https://www.pizzahut.com.my/en/terms-and-conditions). | No working external add-to-cart link verified. | **Second choice** if its cart can be prefilled after store selection; compare actual checkout total for the tester's location. |
| [Sushi King Malaysia](https://sushi-king.com/all-menu/) | Official menu lists bento, donburi, noodles, and sushi. An [RM14.90 value meal](https://sushi-king.com/promotions/all-day-value-meals/) exists, but its terms say **dine-in only**, so it cannot be used as an online-order price. The menu points customers to delivery apps. | No official web checkout with an external add-to-cart link verified. | **Not yet suitable** for the core direct-to-cart promise, despite affordable food. |
| [Subway Malaysia on Oddle](https://subwaymy.oddle.me/en_MY/stores) | An online ordering page offers made-to-order sandwiches and pickup, but ordering depends on outlet and many customizations. Price for the tester's meal has not been verified. | No working external add-to-cart link verified; options such as bread and sauce complicate a blind preset. | **Possible later**, after choosing an outlet and proving cart/variant handoff. |

Do not use a dine-in promotion as the app's estimated online price. For group orders, do not say a chain is integrated until **multiple selected items or a valid combo, with correct quantities and prices**, can be opened in its cart in a fresh mobile browser session. Domino's and Pizza Hut may be more useful because a pizza can serve several people; their promotions still need cart testing.

## Live cart-flow check — 1 December 2026

I tested the public ordering sites in a fresh browser without logging in, paying, or submitting an order. I used postcode **47500** only as an example test area; it is not the team's confirmed delivery or pickup location.

| Site | What I did | Observed result | What it proves |
| --- | --- | --- | --- |
| [Domino's Malaysia deals](https://www.dominos.com.my/menu-onlinedeals) | Selected the Sunway Metro store, then opened the site's own [RM11 Super Tuesday deal link](https://order.dominos.com.my/?vc=943167) in a fresh ordering tab. Selected pickup, postcode 47500, Sunway Metro, and “Now.” | The site said **“Voucher added!”** and showed the RM11 deal in the basket, but also showed **“Add a Pizza”** and **“0 item · RM 11.00 Finish Order.”** | The official link carries a **deal/voucher**, not a chosen pizza. It does **not** meet our promise of a complete cart. A second mechanism would be needed to select flavours, sizes, and quantities. |
| [Pizza Hut Malaysia menu](https://www.pizzahut.com.my/products) | Opened the menu in a fresh browser and clicked “Add” on “RM15 Off Regular Pizza.” | The site required a store/location before accurate menu pricing and item configuration. I could not verify an external item or group-cart link from that flow. | A menu URL and Add button do **not** establish an external cart handoff. Status remains unverified, not impossible. |

**Decision:** Neither chain is currently validated for the promised one-tap group checkout. Do not populate the full pizza database or promise automatic ordering on the strength of these tests. First prove a two-pizza cart handoff for one store and ordering mode. If the chains do not expose a supported way to prefill item choices, the team must either negotiate an integration, choose another restaurant, or change the final step to a recommendation that users finish manually on the restaurant site.

## Other affordable candidates — 1 December 2026

| Restaurant | Why it is worth checking | Limitation to test |
| --- | --- | --- |
| [US Pizza Malaysia](https://uspizza.my/our-menu/) | Its official menu has many pizzas and named group bundles: X-Twin for 2, X-Large for 3, and X-Family for 4–6. Its [FAQ](https://uspizza.my/faq/) describes online ordering, pickup, delivery, and a delivery minimum starting at RM25 depending on area. | The [ordering site](https://order.uspizza.my/) is interactive; no external multi-item cart link has been verified. Bundle prices and local availability need checking at the chosen outlet. **Best next pizza-chain candidate.** |
| [TAPAULAH](https://www.tapaulah.com.my/order) | Has individual rice and noodle meals, plus delivery and pickup. This is useful if a group wants varied meals rather than only pizza. | External multi-item cart handoff remains unverified; outlet and delivery area must be chosen. |
| [Tedboy Pizza](https://www.tedboy.com/pizza) | Official cart and four pizzas listed around RM19–35. It could work for a small group near an outlet. | Only four pizza choices are shown, and delivery timing, coverage, and external cart-link support need testing. |
| [Me'nate Ipoh pizza](https://delivery.menate.com.my/ipoh/product-category/pizza/) | Official online menu lists eight pizzas, including several at RM21.90, with Add to cart links. | The cited storefront is for **Ipoh**. Confirm the tester's area and whether one link can add multiple different pizzas; a single add-to-cart URL is insufficient. |

These are **candidates, not working integrations**. Select the tester's actual area before testing checkout or entering the full menu into the app database.

## Cuisine-neutral shortlist — 1 December 2026

The restaurant does **not** need to sell pizza. The stronger everyday-food candidates below have their own web ordering pages, but none yet has a verified external link that fills a multi-item cart.

| Restaurant | Official ordering evidence and indicative menu prices | Main check before selection |
| --- | --- | --- |
| [Restoran Maju Ahmad](https://restaurant.majuahmad.com/) | **Unavailable: remove from active candidates.** A live browser visit on 1 December 2026 showed “Site is undergoing maintenance” and “Maintenance mode is on.” Earlier search results were stale and incorrectly made this look orderable. | Reconsider only after the public ordering page is restored; do not build against it now. |
| [Malaeka Bistro](https://malaekabistro.com/menu/) | Official menu shows Malay, Sabah, and Western meals, including nasi goreng at RM10.90 and chicken chop at RM16.90. Its [contact information](https://malaekabistro.com/) places it in Kepala Batas, Penang. | Confirm that online checkout works, delivery/pickup coverage, and cart-link support. Only useful if a tester is near the outlet. |
| [TAPAULAH](https://www.tapaulah.com.my/order) | Official ordering site has mixed rice, noodles, and other meals with delivery/pickup. Example visible meals are around RM14.50–19.81. Multiple [outlets](https://www.tapaulah.com.my/contact) cover parts of Klang Valley and Penang. | Select the actual outlet and test a multi-item cart handoff; its outlet selection may prevent a simple deep link. |
| [Penghulu Cafe](https://penghulucafe.shop/) | Official-looking ordering storefront lists chicken chop at RM14.90, chicken chop with drink at RM9.90, burgers around RM6.90–7.90, plus rice and breakfast items. | Confirm the real outlet, delivery/pickup and payment flow first; the public page did not clearly state these. |

Avoid treating a low menu price as a verified checkout total. Do not use a candidate solely because the page has an Add to cart button.

## Delivery is mandatory — 1 December 2026

The team clarified that the MVP must **deliver to the tester**, so pickup-only choices are no longer eligible. The delivery address has not been provided; showing a delivery option or policy does not prove coverage at that address.

| Candidate | Delivery evidence | Current decision |
| --- | --- | --- |
| [TAPAULAH](https://www.tapaulah.com.my/order) | Its [delivery policy](https://www.tapaulah.com.my/delivery-policy) describes same-day third-party delivery, but the user reported Add to Cart failed. My live check found a meal displayed on the menu that was “Sold Out!” in the item popup and did not enter the cart. | **Paused / exclude from active MVP shortlist.** Reconsider only after a real meal reaches the delivery checkout successfully. |
| [US Pizza](https://uspizza.my/faq/) | Official FAQ confirms web delivery, a minimum starting at RM25 depending on coverage, and a 60-minute delivery commitment after order verification. | **Priority for group pizza.** Confirm tester address and cart handoff on its [ordering site](https://order.uspizza.my/). |
| [Foong Da Ma Ricebowl](https://foongdama.dabao.my/) | Its ordering site displays pickup and delivery choices and many rice bowls around RM13.90–16.90. It also publishes some ingredient notes. | **Conditional:** the live browser showed “Sorry, this store is not available right now” for the initially selected Nusa Indah store. Recheck service hours and address before relying on it. |
| [H&H Restaurant](https://order.hnh.com.my/) | Official order site lists delivery in its store information and 4-person set meals around RM74.90, plus individual dishes. | **Conditional:** verify that delivery is enabled at checkout for the tester's address; its public store-information section currently prominently lists pickup. |
| NALÉ Nasi Lemak | Official site offers delivery, but minimum RM100 and at least one day ahead. | **Exclude:** does not fit an affordable spontaneous lunch delivery. |

Earlier candidates Tedboy, Me'nate Ipoh, Malaeka Bistro, and Penghulu Cafe have not yet passed a live **delivery-to-tester** check and should not be presented as delivery-qualified. Restoran Maju Ahmad remains excluded because its site is under maintenance.

## What counts as a fit

The restaurant must sell prepared food on its own website, let the customer review and pay there, serve the tester's area by delivery or pickup, and accept a link from our app that places the chosen combination in the correct cart. We need prices, size/variant IDs, deal rules, portion estimates, and enough reliable menu details to exclude food with ingredients the user wants to avoid. A visible menu or ordinary Add to cart button alone does not prove the cart-link requirement.

## Shortlist

| Restaurant | Evidence from the official site | Cart handoff status | Fit for the first test |
| --- | --- | --- | --- |
| [NALÉ Nasi Lemak](https://thenale.com/pages/how-to-order), Klang Valley | Its [menu](https://thenale.com/collections/all) lists individual prepared meals, including Nasi Kukus Ayam Bakar Gulai at RM21.10 and Indomie Ayam Bakar at RM23.20. Its ordering guide offers online payment and same-day pickup, usually about 1 hour, at several outlets. **Delivery is RM100 minimum and must be booked at least one day ahead.** | **Technically verified for one item:** opening `https://thenale.com/cart/44930502361377:1?storefront=true` in a fresh HTTP session, then reading the same session's `/cart.js`, returned one Beef Rendang, variant `44930502361377`, quantity 1, price RM20.05. This verifies a prefilled Shopify cart, not a completed browser checkout or purchase. | **Best technical candidate for pickup.** Poor fit for an individual, spontaneous delivery lunch because of the minimum order and advance notice. Check the tester's access to an outlet, ten eligible meals, notes, and mobile checkout before choosing it. |
| [TAPAULAH](https://www.tapaulah.com.my/order), multiple Malaysian outlets | Its [ordering page](https://www.tapaulah.com.my/order) lists delivery and mixed meals, but live Add to Cart failed for the user; my tested meal was marked sold out in its popup. | **Ordering failure observed.** No working cart handoff has been demonstrated. | **Exclude pending successful delivery checkout test.** |
| [Uncle Lim Nasi Lemak](https://unclelimnasilemak.com/) | The official site has cart/checkout, but its main products are 5-person and larger sets; its smallest listed set is RM72. | Not tested. | **Reject for this MVP:** a group-order menu does not match one surprise lunch. |
| [Tuk Tuk Malaysia](https://tuktuk.com.my/products/seafood-fried-rice) | The official site has meal products and Add to Cart, but the cited bento requires at least 10 boxes of each item and one day of preparation. | Not tested. | **Reject for this MVP:** catering constraints conflict with an individual spontaneous lunch. |
| [Homeals](https://homeals.my/products/chicken-nasi-lemak) | Publishes a useful ingredient list for Chicken Nasi Lemak, but sells meals that require reheating; pickup is shown as 5+ days. | Not tested. | **Reject for this MVP:** this is not an immediate prepared lunch. |

## Recommended next check

1. Pick the real tester's city/postcode and whether **pickup** is acceptable. If yes and an NALÉ outlet is convenient, test the cart link in a normal mobile browser, choose an outlet and time, inspect the final amount, and check whether the restaurant's order-note field is available. Do not buy until the tester is ready to make the real test order.
2. For same-day delivery, test another restaurant's normal add-to-cart and checkout flow before trying an external cart handoff. TAPAULAH is paused after the reported failure; a menu-only link does not meet the MVP promise.
3. For either site, manually record about ten meals and their official descriptions. Confirm any ingredient exclusions with the restaurant where menu information is incomplete. Treat an order note as a request, not an ingredient-safety confirmation.

## Technical reference

[Shopify's cart permalink guide](https://help.shopify.com/en/manual/checkout-settings/cart-permalink) documents the variant-and-quantity link format used for the NALÉ proof of concept. The test above used public pages and cart state only; it did not submit a payment or order. The price is a snapshot from the restaurant's cart, and the restaurant checkout remains the source of truth.
