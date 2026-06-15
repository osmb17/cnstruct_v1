import Nav from "@/components/Nav";
import Hero from "@/components/Hero";
import ProductShowcase from "@/components/ProductShowcase";
import HowItWorks from "@/components/HowItWorks";
import Structures from "@/components/Structures";
import WhyCnstruct from "@/components/WhyCnstruct";
import Market from "@/components/Market";
import DownloadSection from "@/components/DownloadSection";
import Footer from "@/components/Footer";

export default function Home() {
  return (
    <>
      <Nav />
      <main className="flex-1">
        <Hero />
        <ProductShowcase />
        <HowItWorks />
        <Structures />
        <WhyCnstruct />
        <Market />
        <DownloadSection />
      </main>
      <Footer />
    </>
  );
}
