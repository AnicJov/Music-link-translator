import discord
import json
import re
from requests import get, post
from urllib.parse import urlparse, quote
from bs4 import BeautifulSoup
import dotenv

# TODO: Currently if the requested track is not on the opposite streaming platform,
#       the bot will likely encounter an exception. We probably want to handle
#       this case in the future.

class MyClient(discord.Client):
    spotify_token = None

    async def get_song_title_from_spotify(self, link):
        # TODO: Use spotify API for this instead of just parsing the page title.
        try:
            url = urlparse(link)
        except ValueError as e:
            print('Message failed to parse as a valid URL: ' + str(e))
            return ''

        if url.scheme != 'http' and url.scheme != 'https':
            print('Scheme is neither http or https')
            return
        if url.hostname != 'open.spotify.com':
            print('Hostname is not open.spotify.com')
            return ''

        response = get(url.geturl())

        if response.status_code != 200:
            print('Request to spotify was not successful. Status code: ' + str(response.status_code))
            return ''

        soup = BeautifulSoup(response.text, 'html.parser')
        page_title = soup.title.text

        song_title = page_title.split('-')[0].strip()
        artist = page_title.split(' | Spotify')[0].split('by')[-1].strip()

        return artist + ' - ' + song_title

    async def get_deezer_link(self, song_title):
        url = 'https://api.deezer.com/search?q=' + quote(song_title)

        response = get(url)

        if response.status_code != 200:
            print('Request to deezer search api was not successful. Status code: ' + str(response.status_code))

        search_json = json.loads(response.text)
        track_id = search_json['data'][0]['id']

        try:
            url = 'https://api.deezer.com/track/' + str(track_id)
        except ValueError:
            print('Could not parse track id as string.')
            return ''

        response = get(url)

        if response.status_code != 200:
            print('Request to deezer track api was not successful. Status code: ' + str(response.status_code))
            return ''

        track_json = json.loads(response.text)

        return track_json['link']

    async def get_song_title_from_deezer(self, link):
        try:
            url = urlparse(link)
        except ValueError as e:
            print('Message failed to parse as a valid URL: ' + str(e))
            return ''

        if url.scheme != 'http' and url.scheme != 'https':
            print('Scheme is neither http or https')
            return
        if url.hostname != 'deezer.page.link' and url.hostname != 'deezer.com' and url.hostname != 'www.deezer.com':
            print('Hostname is not a valid deezer hostname.')
            return ''

        track_id = None

        # If the link is a page.link one, we send a request to get
        # redirected to the deezer.com/en/track/{track_id} page
        if url.hostname == 'deezer.page.link':
            response = get(url.geturl())

            if response.status_code != 200:
                print('Request to spotify was not successful. Status code: ' + str(response.status_code))
                return ''

            # TODO: Currently we only support track links, so this will fail for albums,
            # in which case we just skip it for now.
            try:
                track_id = response.url.split('track/')[1]
            except IndexError:
                return ''
        else:
            track_id = url.geturl().split('track/')[1]

        if track_id is None:
            return ''

        try:
            url = 'https://api.deezer.com/track/' + str(track_id)
        except ValueError:
            print('Could not parse track id as string.')
            return ''

        response = get(url)

        if response.status_code != 200:
            print('Request to deezer track api was not successful. Status code: ' + str(response.status_code))
            return ''

        track_json = json.loads(response.text)

        return track_json['artist']['name'] + ' - ' + track_json['title']

    async def get_spotify_link(self, song_title):
        url = 'https://api.spotify.com/v1/search?q=' + quote(song_title) + '&type=track&limit=1'

        headers = { 'Authorization': f'Bearer {self.spotify_token}' }
        response = get(url, headers=headers)

        if response.status_code != 200:
            print('Request to spotify track api was not successful. Status code: ' + str(response.status_code))
            return ''

        track_json = json.loads(response.text)

        return track_json['tracks']['items'][0]['external_urls']['spotify']

    async def on_ready(self):
        print(f'Logged on as {self.user}!')

        data = {'grant_type': 'client_credentials', 'client_id': '426d71ee7b7041b983048eec2e7443af', 'client_secret': '3396b2c051aa44c5ba8a2e0815b24609'}
        response = post('https://accounts.spotify.com/api/token', data=data)

        self.spotify_token = response.json().get('access_token')
        print('Got spotify access token: ' + self.spotify_token)

    async def on_message(self, message):
        if message.author == client.user:
            return

        #print(f'Message from {message.author}: {message.content}')

        regex = r'(https:\/\/open\.spotify\.com\/track\/[A-Za-z0-9]{22}|https:\/\/(www\.)?deezer\.com(\/us)?\/track\/\d+|https:\/\/deezer\.page\.link\/[A-Za-z0-9]{17})'
        regex = re.compile(regex)
        links = set(regex.findall(message.content))

        if links is None:
            return
        if len(links) == 0:
            return

        response = ''

        for link in links:
            link = link[0]
            print(link)

            if 'spotify' in link:
                song = await self.get_song_title_from_spotify(link)
                if not song or len(song) == 0:
                    continue
                deezer_link = await self.get_deezer_link(song)
                if len(deezer_link) == 0:
                    continue
                response += deezer_link + '\n'
            if 'deezer' in link:
                song = await self.get_song_title_from_deezer(link)
                if not song or len(song) == 0:
                    continue
                spotify_link = await self.get_spotify_link(song)
                if len(spotify_link) == 0:
                    continue
                response += spotify_link + '\n'

        if len(response) == 0:
            return

        await message.channel.send(response)


if __name__ == '__main__':
    intents = discord.Intents.default()
    intents.message_content = True

    env = dotenv.load_dotenv()
    discord_token = env.get('DISCORD_TOKEN')

    client = MyClient(intents=intents)
    client.run(discord_token)
