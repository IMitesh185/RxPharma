import { useEffect, useState } from "react";
import { Shell } from "./shell/Shell";
import { Dashboard } from "./screens/Dashboard";
import { Counter } from "./screens/Counter";
import { Receiving } from "./screens/Receiving";
import { Day } from "./screens/Day";
import { Compliance } from "./screens/Compliance";
import { Buying } from "./screens/Buying";
import { Distributors } from "./screens/Distributors";
import { Returns } from "./screens/Returns";
import { Trail } from "./screens/Trail";
import { Udhar } from "./screens/Udhar";
import { Delivery } from "./screens/Delivery";
import { Customers } from "./screens/Customers";
import { Doctors } from "./screens/Doctors";
import { Reports } from "./screens/Reports";
import { Settings } from "./screens/Settings";
import { Bills } from "./screens/Bills";

function routeFromHash(): string {
  const h = location.hash.replace(/^#\/?/, "").split("?")[0];
  return h || "dashboard";
}

export function App() {
  const [route, setRoute] = useState(routeFromHash());
  useEffect(() => {
    const onHash = () => {
      const next = routeFromHash();
      if (next === route) return;
      if (!window.dispatchEvent(new Event("rxpharma-before-navigation", { cancelable: true }))) {
        history.replaceState(null, "", "#/" + route);
        return;
      }
      setRoute(next);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [route]);

  return (
    <Shell route={route} onNav={(r) => { location.hash = "#/" + r; }}>
      {route === "settings" ? <Settings /> : route === "bills" ? <Bills /> : route === "billing" ? <Counter /> : route === "receiving" ? <Receiving /> : route === "day" ? <Day /> : route === "compliance" ? <Compliance /> : route === "buying" ? <Buying /> : route === "distributors" ? <Distributors /> : route === "returns" ? <Returns /> : route === "trail" ? <Trail /> : route === "udhar" ? <Udhar /> : route === "delivery" ? <Delivery /> : route === "customers" ? <Customers /> : route === "doctors" ? <Doctors /> : route === "reports" ? <Reports /> : <Dashboard />}
    </Shell>
  );
}
