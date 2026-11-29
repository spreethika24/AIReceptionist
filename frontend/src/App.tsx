import { useEffect, useState } from "react";
import VoiceAssistant from "./VoiceAssistant";
import { prefetchWebCall } from "./lib/api";

const services = [
  { name: "General Dentistry", text: "Checkups, cleaning and fillings." },
  { name: "Cosmetic Dentistry", text: "Teeth whitening and smile makeovers." },
  { name: "Dental Implants", text: "Replacement for missing teeth." },
  { name: "Orthodontics", text: "Braces and clear aligners." },
  { name: "Pediatric Care", text: "Gentle dental care for children." },
  { name: "Emergency Care", text: "Same-day help for toothache and injuries." },
];

const doctors = [
  { name: "Dr. Ananya Sharma", role: "Chief Dental Surgeon", exp: "12 years" },
  { name: "Dr. Rohan Mehta", role: "Cosmetic Dentist", exp: "9 years" },
  { name: "Dr. Priya Nair", role: "Pediatric Dentist", exp: "8 years" },
];

export default function App() {
  const [showAssistant, setShowAssistant] = useState(false);

  // Warm up: fetch the call config now so clicking the button connects faster.
  useEffect(() => {
    prefetchWebCall();
  }, []);

  return (
    <div>
      <header className="header">
        <div className="container header-inner">
          <h2 className="logo">BrightSmile Dental Clinic</h2>
          <nav>
            <a href="#services">Services</a>
            <a href="#about">About</a>
            <a href="#doctors">Doctors</a>
            <a href="#contact">Contact</a>
            <button onClick={() => setShowAssistant(true)}>Book Appointment</button>
          </nav>
        </div>
      </header>

      <section className="hero">
        <div className="container hero-inner">
          <div className="hero-text">
            <h1>Dental care for the whole family</h1>
            <p>
              Regular checkups, treatments and emergency care. Book your appointment by
              talking to our voice assistant, no forms needed.
            </p>
            <button onClick={() => setShowAssistant(true)}>Book Appointment</button>
          </div>
          <img src="/hero.png" alt="Dentist with a patient" />
        </div>
      </section>

      <section id="services" className="container section">
        <h2>Our Services</h2>
        <div className="cards">
          {services.map((s) => (
            <div className="card" key={s.name}>
              <h3>{s.name}</h3>
              <p>{s.text}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="about" className="grey">
        <div className="container section">
          <h2>About Us</h2>
          <p>
            BrightSmile has been treating families for over 15 years. We explain every
            treatment before we start and give you a clear estimate up front.
          </p>
          <ul>
            <li>Experienced doctors</li>
            <li>Modern equipment</li>
            <li>Insurance and EMI accepted</li>
          </ul>
        </div>
      </section>

      <section id="doctors" className="container section">
        <h2>Our Doctors</h2>
        <div className="cards">
          {doctors.map((d) => (
            <div className="card" key={d.name}>
              <h3>{d.name}</h3>
              <p>{d.role}</p>
              <p className="small">{d.exp} experience</p>
            </div>
          ))}
        </div>
      </section>

      <section id="contact" className="grey">
        <div className="container section">
          <h2>Contact</h2>
          <p>Phone: +91 1234567890</p>
          <p>Email: hello@brightsmile.in</p>
          <p>Address: 42 Boat Avenue, ABC Nagar, Chennai</p>
          <p>Timings: Mon to Sat, 9 AM to 8 PM</p>
          <button onClick={() => setShowAssistant(true)}>Start voice booking</button>
        </div>
      </section>

      <footer className="footer">
        <p>© 2026 BrightSmile Dental Clinic</p>
      </footer>

      {showAssistant && <VoiceAssistant onClose={() => setShowAssistant(false)} />}
    </div>
  );
}
