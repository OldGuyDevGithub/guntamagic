<img src="https://raw.githubusercontent.com/OldGuyDevGithub/guntamagic/main/custom_components/guntamagic/brand/icon.png" width="128" alt="guntamagic logo: a boiler with a flame and sparkles" />

<h1>Guntamagic Custom Component for Home Assistant</h1>

<p>A custom Home Assistant integration that connects to your Guntamatic heating system via the Modbus/WEB interface and exposes sensors and controls directly in Home Assistant.</p>

<p>For the integration to work you need the Modbus key for your Guntamatic device, available at <a target="_blank" rel="noopener noreferrer" href="https://www.guntamatic.com/">https://www.guntamatic.com/</a></p>

<h2>Supported Devices</h2>
<ul>
  <li>Guntamatic BMK</li>
  <li>Guntamatic BMK Hybrid</li>
  <li>Guntamatic BMK Vario (Wood/Pellets)</li>
  <li>Guntamatic Biostar</li>
  <li>Guntamatic Powerchip</li>
</ul>

<h2>Features</h2>
<ul>
  <li><strong>Sensors</strong> — boiler temperature, buffer temperatures, heating circuits, hot water, CO₂, power, operating hours, fuel counter and many more</li>
  <li><strong>Controller Program select</strong> — set the boiler program (Off / Normal / Hot Water / Heating / Setback, and Manual for supported devices) directly from Home Assistant</li>
  <li><strong>Heating Circuit Program select</strong> — set the program for each of up to 9 heating circuits (HK 0–8) individually</li>
  <li><strong>Boiler release select</strong> — Auto / Off / Continuous (via Modbus/TCP)</li>
  <li><strong>Hot water reload buttons</strong> — trigger reloading for each present hot water and additional hot water circuit</li>
  <li><strong>Multi-language</strong> — full translations in German, English, French and Italian</li>
</ul>

<img src="https://github.com/OldGuyDevGithub/guntamagic/blob/main/media/device.png" alt="device" />
<p>&nbsp;</p>
<img src="https://github.com/OldGuyDevGithub/guntamagic/blob/main/media/controls.png" alt="controls" />

<h2>Modbus/TCP</h2>
<p>The web interface (<code>daqdata.cgi</code>) only reports the <em>current state</em> of the controller and heating circuits (e.g. HEIZEN, ABSENKEN, BOILER, ABTAUEN), not the <em>configured</em> program. The integration therefore reads the configured programs, the boiler release and the hot water reload state via Modbus/TCP (port 502), using the same key, as described in the Guntamatic interface documentation. It opens a short connection once a minute and closes it again; the controller allows only one Modbus connection at a time.</p>
<p>If Modbus/TCP is not reachable, the program selects show the last value set from Home Assistant and the boiler release select is not created.</p>

<h2>Installation</h2>
<p>Install via <a href="https://hacs.xyz/" target="_blank">HACS</a> by adding this repository as a custom repository, or copy the <code>custom_components/guntamagic</code> folder into your Home Assistant <code>config/custom_components</code> directory.</p>

<p>&nbsp;</p>
<p>If you find this integration useful, consider supporting the development:</p>
<p>
  <a href="https://ko-fi.com/oldguydevelopment" target="_blank"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Ko-fi" /></a>
  &nbsp;
  <a href="https://www.buymeacoffee.com/oldguydevelopment" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="40" /></a>
</p>
