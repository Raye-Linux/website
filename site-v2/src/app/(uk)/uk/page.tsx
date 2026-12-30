import { HomePage } from "@/components/home-page";
import { homeMetadata } from "@/lib/metadata";
export const metadata = homeMetadata("uk");
export default function Page() { return <HomePage locale="uk" />; }
